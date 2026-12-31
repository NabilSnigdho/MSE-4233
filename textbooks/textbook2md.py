#!/usr/bin/env python3
"""Turn a textbook PDF that has a text layer into one Markdown file per section.

Usage: python3 textbooks/textbook2md.py [bhaduri|meyers|schuler|gupta|wright ...]   # default: all
Reads <book>/main.pdf, writes <book>/md/. Sections come from the PDF's bookmarks. Maths is
plain text with _sub/^sup; fractions and roots are rebuilt from the rules drawn on the page.
"""
import os, re, shutil, sys, tempfile, unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parent
# top/bottom: running header and footer bands (pt). size: body text. label: fonts of figure lettering.
# tables: rebuild ruled tables. side: captions may sit beside the text column.
# over: how far (pt) a numerator may overhang its bar. split: end paragraphs after captions and at "X = meaning" lines. glyphs: characters to replace, by font.
# bold: extra fonts to treat as bold (numbered subsection headings); cell: gap between table cells set in small type.
BOOKS = {
    "bhaduri": dict(dir="mechanical-properties-and-working-of-metals-and-alloys", tall=True, cols=2, top=56, bottom=770, size=10,
                    label=r"TimesNewRoman|Arial|Helvetica", depth=3),
    "meyers": dict(dir="mechanical-behavior-of-materials", tall=True, cols=1, top=None, bottom=None, size=9.5,
                   label=r"^Univers", depth=3),
    "schuler": dict(dir="metal-forming-handbook", cols=1, top=None, bottom=None, size=10,
                    label=r"^Helvetica|^Arial|^Univers$", depth=3),
    # figures are images, so Arial is captions and tables here, never lettering
    "gupta": dict(dir="steel-rolling", cols=1, top=None, bottom=None, size=11, label=r"$^", depth=3, tables=True, side=False, over=6, split=True,
                  glyphs={"Symbol": dict(zip("abdgmpqD", "αβδγμπθΔ")), "Wingdings": {"q": ""},
                          "": dict(zip("∆µºĸксҚά", "Δμ°kkcKα"))}),
    "wright": dict(dir="wire-technology", tall=True, cols=1, top=None, bottom=603, size=11, label=r"^Helvetica", depth=3, side=False, split=True, bold=r"OTce3d", cell=8,
                   glyphs={"AdvSymb": dict(zip("abdefgmprsD", "αβδεφγμπρσΔ")), "AdvPi1": {"+": "±"}, "AdvTpi1": {"0": "″"}, "P4C4E51": {"‘": "ℓ"}}),
}

# --- Bhaduri: maths fonts carry TeX glyph numbers but wrong Unicode, so write correct ToUnicode maps ---
CMSY = {0: "−", 1: "·", 2: "×", 3: "*", 6: "±", 7: "∓", 14: "°", 17: "≡", 20: "≤", 21: "≥", 24: "∼", 25: "≈", 28: "≪", 29: "≫",
        138: "]", "onequarter": "=", "onehalf": "[", "eth": "(", "Thorn": ")", "thorn": "+", "zero": "′", "slash": "∝", "p": "√",
        "f": "{", "g": "}", "j": "|", "k": "∥", "six": "≠", "exclam": "→", "quoteright": "≃", "G": "G", "ffi": "‾"}
CMEX = {0: "(", 1: ")", 2: "[", 3: "]", 8: "{", 9: "}", 16: "(", 17: ")", 18: "(", 19: ")", 20: "[", 21: "]", 26: "{", 27: "}",
        "space": "(", "exclam": ")", "quotedbl": "[", "numbersign": "]", "parenleft": "{", "parenright": "}", "h": "[", "i": "]",
        "n": "{", "o": "}", "Z": "∫", "R": "∫", "X": "∑", "P": "∑", "p": "√", "q": "√", "r": "√", "s": "√", "ffi": "‾"}
CMMI = {":": ".", ";": ",", "=": "/", "@": "∂"}
GREEK = dict(zip("abcdeghjklmnpqrsuvwxD/[\\", "αβγδεηθκλμνξπρστφχψωΔφ><"))
NUMBERED = {"/C27": "σ", "/C176": "°", "/C210": "®"}     # glyphs known only by number
SYM = {")": "∴", "*": "∵", "D": "Δ"}
# Meyers (MathTime) and Schuler (Mathematical Pi)
NAMED = {"Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
         "parenleft": "(", "parenright": ")", "bracketleft": "[", "bracketright": "]", "braceleft": "{", "braceright": "}",
         "summation": "∑", "integral": "∫", "radical": "√", "product": "∏", "vextendsingle": "|"}
PI1 = dict(zip("abw3#s\xab[mh.r$", "αβφ×≤σε∅μη>ρ≥"))


def fix_fonts(src, dst):
    import pikepdf
    pdf, done = pikepdf.open(src), set()
    for pg in pdf.pages:
        for f in (pg.Resources.get("/Font") or {}).values():
            if f.objgen in done: continue
            done.add(f.objgen)
            name = str(f.BaseFont); m = {}
            enc = f.get("/Encoding")
            if re.search(r"P4C4E(74|46)", name) and isinstance(enc, pikepdf.Dictionary):
                tab, c = CMSY if "4E74" in name else CMEX, 0
                for x in enc.get("/Differences", []):
                    if not isinstance(x, pikepdf.Name): c = int(x); continue
                    g = str(x)[1:]; k = int(g[1:]) if re.fullmatch(r"C\d+", g) else g
                    m[c] = tab.get(k, "\u200b"); c += 1       # bracket pieces, radical rules -> nothing
            elif "P4C4E74" in name:
                m = {188: "=", 189: "[", 222: ")", 240: "(", 254: "+", 48: "′"}
            elif "P4C4E51" in name or "AdvSymb" in name:
                m, c = {ord(a): b for a, b in CMMI.items()} if "P4C4E51" in name else {}, 0
                for x in enc.get("/Differences", []) if isinstance(enc, pikepdf.Dictionary) else []:
                    if not isinstance(x, pikepdf.Name): c = int(x); continue
                    if str(x) in NUMBERED: m[c] = NUMBERED[str(x)]
                    c += 1
            elif "PSMP" in name: m = {ord(a): b for a, b in GREEK.items()}
            elif "PSSym" in name or "PSMSAM" in name: m = {ord(a): b for a, b in SYM.items()}
            elif "MathematicalPi-One" in name: m = {ord(a): b for a, b in PI1.items()}
            elif "MathematicalPi-Three" in name: m = {60: "≈"}
            elif re.search("RMTMI|MTEX", name) and isinstance(enc, pikepdf.Dictionary):
                c = 0
                for x in enc.get("/Differences", []):
                    if not isinstance(x, pikepdf.Name): c = int(x); continue
                    g = re.sub(r"(big|Big|bigg|Bigg|text|display|1)$", "", str(x)[1:]); g = re.sub(r"(big|Big)$", "", g)
                    if g in NAMED: m[c] = NAMED[g]
                    elif re.search(r"(tp|bt|ex|mid)$", g): m[c] = NAMED.get(re.sub(r"(tp)$", "", g), "\u200b")
                    c += 1
            if not m: continue
            old = {}
            if "/ToUnicode" in f and "MathematicalPi" not in name and "Adv" not in name:   # keep what was already right
                txt = f.ToUnicode.read_bytes().decode("latin1")
                for a, b in re.findall(r"<([0-9A-Fa-f]{2})>\s*<([0-9A-Fa-f]{4})>(?!\s*<)", txt): old[int(a, 16)] = chr(int(b, 16))
                for a, b, u in re.findall(r"<([0-9A-Fa-f]{2})>\s*<([0-9A-Fa-f]{2})>\s*<([0-9A-Fa-f]{4})>", txt):
                    for k in range(int(a, 16), int(b, 16) + 1): old[k] = chr(int(u, 16) + k - int(a, 16))
            m = {**old, **m}
            rows = "\n".join(f"<{c:02x}> <{u.encode('utf-16-be').hex()}>" for c, u in m.items())
            cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Fix def /CMapType 2 def\n"
                    f"1 begincodespacerange <00> <ff> endcodespacerange\n{len(m)} beginbfchar\n{rows}\nendbfchar\n"
                    "endcmap CMapName currentdict /CMap defineresource pop end end")
            f["/ToUnicode"] = pdf.make_stream(cmap.encode())
    pdf.save(dst)


# --- page -> ordered lines ---
class G:
    __slots__ = "x0 x1 y s f c h".split()          # h: extra height (rebuilt fractions)
    def __init__(g, x0, x1, y, s, f, c, h=0): g.x0, g.x1, g.y, g.s, g.f, g.c, g.h = x0, x1, y, s, f, c, h


PUA = {0xf8eb: "(", 0xf8f6: ")", 0xf8ee: "[", 0xf8f9: "]", 0xf8ec: None, 0xf8ed: None, 0xf8f7: None, 0xf8f8: None}


def clean(t):
    t = "".join(unicodedata.normalize("NFKC", c) if "\ufb00" <= c <= "\ufb06" else c for c in t)
    t = t.replace("\u200b", "").replace("\u00ad", "-").replace("◦", "°").replace("⋅", "·")
    t = t.translate(PUA)
    t = re.sub(r"[\x00-\x1f\u203e\ufffd\ue000-\uf8ff]", "", t)
    return re.sub(r"[ \t\u00a0]+", " ", t).strip()


def text_of(gs, base, size):
    """One visual line's glyphs -> text with _{sub} and ^{sup}."""
    out, prev, mode = [], None, ""
    cell = CFG.get("cell", 18) if 8.5 < size < CFG["size"] - .5 and not any("OT46dcae" in g.f for g in gs) else 18   # gap between table cells; not in captions
    for g in sorted(gs, key=lambda g: g.x0):
        m = ""
        if g.s <= size * .82 and not g.h and g.c.strip() and g.c not in "°":
            m = "_" if g.y > base + .7 else "^" if g.y < base - 1.2 else ""
        gap = g.x0 - prev.x1 if prev else 0
        if not g.c.strip():
            if mode: out.append("}"); mode = ""
            out.append(" "); continue
        if m != mode:
            if mode: out.append("}")
            if gap > .18 * size: out.append(" | " if gap > cell else " ")
            if m: out.append(m + "{")
            mode = m
        elif prev and gap > .18 * size: out.append(" | " if gap > cell else " ")
        out.append(g.c); prev = g
    if mode: out.append("}")
    t = clean("".join(out))
    t = re.sub(r"([_^])\{(\w)\}", r"\1\2", t)
    t = re.sub(r"\^\{?(′+)\}?", r"\1", re.sub(r"[_^]\{\s*\}", "", t))
    t = re.sub(r" (?=[_^][{\w])", "", t)
    return re.sub(r"(\| )+\|", "|", t).strip(" |")


def rebuild(gs, rules, size):
    """Replace glyphs around each fraction bar or under each radical bar by one synthetic glyph."""
    for x0, x1, y in sorted(rules, key=lambda r: r[1] - r[0]):
        inx = [g for g in gs if g.c.strip() and x0 - 1.5 <= (g.x0 + g.x1) / 2 <= x1 + 1.5]
        root = next((g for g in gs if g.c == "√" and abs(g.x1 - x0) < 2.5 and y - 8 < g.y < y + 22), None)
        lim = 1.55 * size
        below = [g for g in inx if y < g.y - g.h * .4 <= y + lim and g is not root]
        if root and below:
            t = text_of(below, max(Counter(round(g.y, 1) for g in below).items(), key=lambda k: k[1])[0], max(g.s for g in below))
            base = max(Counter(round(g.y, 1) for g in below).items(), key=lambda k: k[1])[0]
            new = G(root.x0, x1, base, size, "", f"√({t})", 1)
            gs = [g for g in gs if g not in below and g is not root] + [new]; continue
        above = [g for g in inx if y - lim <= g.y + g.h * .4 <= y + 1 and g is not root]
        if not above or not below: continue
        # a real fraction is centred on its bar and nothing sticks out either side
        over = CFG.get("over", 3)
        wide = lambda q: min(g.x0 for g in q) < x0 - over or max(g.x1 for g in q) > x1 + over
        if wide(above) or wide(below): continue
        part = []
        for q in (above, below):
            b = Counter(round(g.y, 1) for g in q if g.s >= max(h.s for h in q) * .9).most_common(1)[0][0]
            t = text_of(q, b, max(g.s for g in q)); part.append(t if re.fullmatch(r"[\w.√Δ]+", t) else f"({t})")
        if "()" in part: continue
        s = max(g.s for g in above + below)
        new = G(x0, x1, y + .28 * s, max(s, size * .85), "", f"{part[0]}/{part[1]}", s * .9)
        gone = set(map(id, above + below)); gs = [g for g in gs if id(g) not in gone] + [new]
    return gs


def snap(tall, gs, size):
    """TeX's extensible brackets hang from their top; move each to the baseline of what it encloses."""
    for g in tall:
        near = [h for h in gs if h.c.strip() and (h.s > size * .82 or h.h) and .3 * size < h.y - g.y < 2.3 * size
                and min(abs(h.x0 - g.x1), abs(g.x0 - h.x1)) < .7 * size]
        if near: g.y = min(near, key=lambda h: min(abs(h.x0 - g.x1), abs(g.x0 - h.x1)) + .2 * abs(h.y - g.y - size)).y


CAP = re.compile(r"^\W*(Fig(?:ure|\.)|Table)\s*[A-Z]?\d+(\s?\.\s?\d+)*")
TABLE = 9                                              # item kind of a finished Markdown table
CFG = DOC = None
def init(key, path):
    global CFG, DOC
    CFG, DOC = BOOKS[key], pymupdf.open(path)


def glyph(ch, font):
    for f, m in CFG.get("glyphs", {}).items():
        if f in font: ch = m.get(ch, ch)
    return ch


def read_tables(p, blocks, sideways, size):
    """Ruled tables -> [(y, Rect, Markdown)]; their glyphs are taken out of blocks.
    sideways: glyphs of text that reads up the page, in the coordinates of the page turned upright."""
    out = []
    for t in sorted(p.find_tables().tables, key=lambda t: t.bbox[1]):
        box = pymupdf.Rect(t.bbox); inside = []
        if t.row_count < 2 and t.col_count < 3: continue
        grid, H = [row.cells for row in t.rows], p.rect.height
        turn = lambda c: c and (H - c[3], c[0], H - c[1], c[2])
        area, src = tuple(box), blocks
        if sideways and sum(box.contains(pymupdf.Point(g.y, H - g.x0)) for g in sideways) > 60:
            grid = [[turn(row[k]) for row in reversed(grid)] for k in range(len(grid[0]))]
            area, src = turn(area), [(None, sideways)]
        for _, gs in src:
            q = [g for g in gs if area[0] - 1 <= (g.x0 + g.x1) / 2 <= area[2] + 1 and area[1] <= g.y - g.s * .3 <= area[3]]
            ids = set(map(id, q)); gs[:] = [g for g in gs if id(g) not in ids]; inside += q
        words = []                                     # a word goes whole into the smallest cell around its centre
        for g in inside:
            if words and g.c.strip() and words[-1][-1].c.strip() and abs(g.x0 - words[-1][-1].x1) < 2: words[-1].append(g)
            else: words.append([g])
        cells, held = [c for row in grid for c in row if c], {}
        for w in words:
            x, y = (w[0].x0 + w[-1].x1) / 2, w[0].y - w[0].s * .3
            home = [c for c in cells if c[0] - 1 <= x <= c[2] + 1 and c[1] <= y <= c[3]]
            if home: held.setdefault(min(home, key=lambda c: (c[2] - c[0]) * (c[3] - c[1])), []).extend(w)
        rows = []
        for row in grid:
            cells = []
            for c in row:
                gs = held.get(c, [])
                ink = [g for g in gs if g.c.strip()]
                if not ink: cells.append(""); continue
                s = Counter(round(g.s, 1) for g in ink).most_common(1)[0][0]; lines = []
                for g in sorted((g for g in ink if g.s > s * .82), key=lambda g: g.y):
                    if lines and g.y - lines[-1] < 2.6: continue
                    lines.append(g.y)
                part = [[] for _ in lines]
                for g in gs: part[min(range(len(lines)), key=lambda i: abs(lines[i] - g.y))].append(g)
                cells.append(" ".join(filter(None, (text_of(q, y, s).replace(" | ", " ") for q, y in zip(part, lines)))).replace("|", "/"))
            rows.append(cells)
        rows = [r for r in rows if any(r)]
        if not rows: continue
        md = ["| " + " | ".join(r) + " |" for r in rows]
        out.append((box.y0, box, "\n".join([md[0], "|" + "---|" * len(rows[0])] + md[1:])))
    return out


def parse(pno):
    """-> (page number votes, [(kind, text, x0, indent, gap, width_ratio)])"""
    p, size = DOC[pno], CFG["size"]
    H, W = p.rect.height, p.rect.width
    blocks, votes, labels, sideways, turned = [], [], [], [], []
    for b in p.get_text("rawdict", flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        gs, lab = [], 0
        for l in b.get("lines", []):
            if abs(l["dir"][1]) > .1:
                t = clean("".join(c["c"] for s in l["spans"] for c in s["chars"]))
                if CFG.get("tables") and l["dir"][1] < -.9:
                    q = [G(H - c["bbox"][3], H - c["bbox"][1], c["origin"][0], s["size"], s["font"], glyph(c["c"], s["font"])) for s in l["spans"] for c in s["chars"]]
                    sideways += q; turned.append((q, t)); continue
                if 40 < l["bbox"][1] and len(t) > 2: labels.append(t)
                continue
            for s in l["spans"]:
                for c in s["chars"]:
                    ch = glyph(c["c"], s["font"])
                    if CFG.get("split") and c["bbox"][2] - c["bbox"][0] < .01 and gs and ch.isalpha():
                        gs[-1].c += ch; continue       # rest of a ligature: no width of its own, so it would sort wrongly
                    y, z = c["origin"][1], s["size"]
                    if CFG.get("split") and z > 1.3 * size and ch in "()[]{}": y, z = y - (z - size) / 2, size   # tall bracket, hung low
                    gs.append(G(c["bbox"][0], c["bbox"][2], y, z, s["font"], ch))
        if any(g.c.strip() for g in gs): blocks.append((pymupdf.Rect(b["bbox"]), gs))
    # running header / footer
    top, bot = CFG["top"] or H * .09, CFG["bottom"] or H * .955
    keep = []
    for r, gs in blocks:
        ys = [g.y for g in gs if g.c.strip()]
        if max(ys) < top or min(ys) > bot:
            t = clean("".join(g.c for g in sorted(gs, key=lambda g: (round(g.y / 3), g.x0))))
            for m in re.findall(r"^[\dlI ]{1,6}(?=\D|$)|(?<=\D)[\dlI ]{1,6}$", t):
                m = re.sub(r"\s", "", m).translate(str.maketrans("lI", "11"))
                if m.isdigit(): votes.append(pno + 1 - int(m))
            continue
        keep.append((r, gs))
    tables = read_tables(p, keep, sideways, size) if CFG.get("tables") else []
    left = set(map(id, sideways))
    labels += [t for q, t in turned if len(t) > 2 and any(id(g) in left for g in q)]
    if tables:                                         # shrink each block to the glyphs left outside the tables
        keep = [(pymupdf.Rect(min(g.x0 for g in q), min(g.y - g.s for g in q), max(g.x1 for g in q), max(g.y for g in q) + 2), gs)
                for _, gs in keep if (q := [g for g in gs if g.c.strip()])]
    rules = []
    for d in p.get_drawings():
        for it in d["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < .3: a, b, y = it[1].x, it[2].x, it[1].y
            elif it[0] == "re" and it[1].height < 1.3: a, b, y = it[1].x0, it[1].x1, (it[1].y0 + it[1].y1) / 2
            else: continue
            a, b = min(a, b), max(a, b)
            if 3 < b - a < 260: rules.append((a, b, y))
    rules = list(dict.fromkeys((round(a, 1), round(b, 1), round(y, 1)) for a, b, y in rules))
    rules = [u for u in rules if not any(b.y0 - 2 < u[2] < b.y1 + 2 for _, b, _ in tables)]
    if len(rules) > 60: rules = []                     # hatching, not maths
    for i, (r, gs) in enumerate(keep):                 # Bhaduri: root bars are runs of a dash glyph
        run = []
        for g in sorted((g for g in gs if g.c == "‾"), key=lambda g: (round(g.y), g.x0)):
            if run and abs(g.y - run[-1].y) < .6 and g.x0 - run[-1].x1 < 1.5: run.append(g); continue
            if run: rules.append((run[0].x0, run[-1].x1, run[0].y))
            run = [g]
        if run: rules.append((run[0].x0, run[-1].x1, run[0].y))
        keep[i] = (r, [g for g in gs if g.c != "‾"])
    # figure lettering
    body = []
    for r, gs in keep:
        ink = [g for g in gs if g.c.strip()]
        t = clean("".join(g.c for g in gs))
        if sum(bool(re.search(CFG["label"], g.f)) or g.s < 6.5 for g in ink) > .7 * len(ink) and not CAP.match(t):
            t = clean(" ".join("".join(g.c for g in gs).split()))
            if re.search(r"[A-Za-z]{2}", t): labels.append(t)
        else: body.append((r, ink if False else gs))
    # reading order: full-width blocks split the page into bands, columns are read within a band
    mid = W / 2
    def col(r): return 2 if r.x0 < mid - 25 and r.x1 > mid + 25 else 0 if (r.x0 + r.x1) / 2 < mid else 1
    if CFG["cols"] == 1: groups = [(0, body)]
    else:
        groups, band = [], []
        def flush():
            for c in (0, 1):
                q = [x for x in band if col(x[0]) == c]
                if q: groups.append((c, q))
            band.clear()
        for x in sorted(body, key=lambda x: x[0].y0):
            if col(x[0]) == 2: flush(); groups.append((2, [x]))
            else: band.append(x)
        flush()
    items, side = [], []
    if CFG["cols"] == 1 and body and CFG.get("side", True):                       # captions set beside the text column
        q = [r for r, gs in body if r.width > W * .45]
        if q:
            L, R = min(r.x0 for r in q), max(r.x1 for r in q)
            sd = [x for x in body if x[0].x1 < L + 2 or x[0].x0 > R - 2]
            groups = [(0, [x for x in body if x not in sd])] + [(3, [x]) for x in sorted(sd, key=lambda x: x[0].y0)]
    for c, q in groups:
        if not q: continue
        L, R = min(r.x0 for r, _ in q), max(r.x1 for r, _ in q)
        gs = [g for _, z in q for g in z]
        y0, y1 = min(r.y0 for r, _ in q), max(r.y1 for r, _ in q)
        bars = [u for u in rules if L - 3 < u[0] and u[1] < R + 3 and y0 - 3 < u[2] < y1 + 3]
        tall = [g for g in gs if g.c in "()[]{}|∑∫" and re.search("P4C$|P4C4E46|MTEX", g.f)]
        if CFG.get("tall"):
            tall = [g for g in tall if not any(abs(h.y - g.y) < 1 and h is not g and h.c.isalnum() and h.s > size * .82
                    and min(abs(h.x0 - g.x1), abs(g.x0 - h.x1)) < size for h in gs)]
            inner = [g for g in tall if any(a - 1 < (g.x0 + g.x1) / 2 < b + 1 and abs(y - g.y) < 1.7 * size for a, b, y in bars)]
            outer = [g for g in tall if g not in inner]
            gs = [g for g in gs if g not in tall]
            snap(inner, gs, size); gs = rebuild(gs + inner, bars, size); snap(outer, gs, size); gs += outer
        else: gs = rebuild(gs, bars, size)
        # cluster baselines of full-size glyphs, attach small ones to the nearest
        big = [g for g in gs if g.c.strip() and (g.s > size * .82 or g.h)] or [g for g in gs if g.c.strip()]
        lines = []
        for g in sorted(big, key=lambda g: g.y):
            if lines and g.y - lines[-1][0] < 2.6: lines[-1][1].append(g)
            else: lines.append([g.y, [g]])
        for l in lines: l[0] = Counter(round(g.y, 1) for g in l[1]).most_common(1)[0][0]
        ids = set(map(id, big)); rest = [g for g in gs if id(g) not in ids]; extra = []
        for g in rest:
            near = [l for l in lines if -.75 * size < g.y - l[0] < .5 * size] if g.c.strip() else [l for l in lines if abs(g.y - l[0]) < 2.6]
            near = [l for l in near if any(abs(g.x0 - h.x1) < size or h.x0 - 1 < g.x0 < h.x1 + 1 for h in l[1])] or ([] if g.c.strip() else near)
            if near: min(near, key=lambda l: abs(g.y - l[0]) + (0 if g.y > l[0] else .5))[1].append(g)
            elif g.c.strip(): extra.append(g)
        for g in sorted(extra, key=lambda g: g.y):       # small-print lines: tables, captions, footnotes
            l = next((l for l in lines if len(l) == 3 and abs(l[0] - g.y) < 2), None)
            if l: l[1].append(g)
            else: lines.append([g.y, [g], "small"])
        lines.sort(key=lambda l: l[0]); prev = None
        for l in lines:
            while tables and tables[0][0] < l[0]: items.append((tables.pop(0)[2], 0, 99, 1, size, False, TABLE)); prev = None
            s = max(g.s for g in l[1]) if len(l) == 3 else size
            t = text_of(l[1], l[0], min(s, max(g.s for g in l[1] if g.c.strip())))
            if not t: continue
            xs = [g for g in l[1] if g.c.strip()]
            x0, x1 = min(g.x0 for g in xs), max(g.x1 for g in xs)
            bold = sum("Bold" in g.f or ".B" in g.f or "OT3b" in g.f or bool(CFG.get("bold") and re.search(CFG["bold"], g.f)) for g in xs) > .6 * len(xs)
            big_ = Counter(round(g.s, 1) for g in xs).most_common(1)[0][0]
            it = (t, x0 - L, l[0] - prev if prev is not None else 99, (x1 - x0) / max(R - L, 1), big_, bold, c)
            (side if c == 3 else items).append(it); prev = l[0]
    items += [(t[2], 0, 99, 1, size, False, TABLE) for t in tables]
    return votes, items, side, labels


# --- lines -> sections ---
def norm(s): return re.sub(r"[^a-z0-9]", "", clean(s).lower())
def slug(s): return re.sub(r"[^a-z0-9.]+", "-", clean(s).lower()).strip("-.")[:70]


def join(lines, vocab):
    out = ""
    for t in lines:
        if out.endswith("-") and re.match(r"[a-z]", t):
            a, b = re.search(r"([A-Za-z]*)-$", out)[1], re.match(r"[a-z]+", t)[0]
            out = out + t if vocab[(a + "-" + b).lower()] > vocab[(a + b).lower()] else out[:-1] + t
        else: out += (" " if out else "") + t
    return out


def is_eq(t):
    if re.search(r"\(\d+\.\d+[a-z]?(\.\d+)?\)$", t) and re.search(r"[=<>≤≥≈∝]", t): return True
    words = re.findall(r"[A-Za-z]{4,}", t)
    return bool(re.search(r"[=≈∝≤≥]", t)) and len(words) <= 2 and len(t) < 160


def convert(key):
    cfg = BOOKS[key]; d = ROOT / cfg["dir"]; src = d / "main.pdf"
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False).name; fix_fonts(src, tmp)
    path = tmp
    doc = pymupdf.open(path); n = len(doc)
    with ProcessPoolExecutor(min(9, os.cpu_count() or 4), initializer=init, initargs=(key, path)) as ex:
        pages = list(ex.map(parse, range(n), chunksize=8))
    os.unlink(tmp)
    vocab = Counter()
    for _, items, _, _ in pages:
        for it in items:
            if it[6] == TABLE: continue
            vocab.update(w.lower() for w in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*(?![\w-]*-$)", it[0]))
    prn = []
    for i in range(n):
        near = Counter(v for q in pages[max(0, i - 6):i + 7] for v in set(q[0]) if -5 < v < 40)
        prn.append(i + 1 - near.most_common(1)[0][0] if near else None)
    prn = [v if v and v > 0 else None for v in prn]

    # bookmarks -> chapters and headings
    heads, chap, stop, part = {}, None, n + 1, ""
    SKIP = r"^(cover|half[- ]title|title( page)?|copyright( page)?|dedication page|acknowledgement|(brief |detailed )?contents|table of contents|e-.*\.pdf|about the author|preface.*|contributors|a note to.*|-+|handbuch.*)$"
    for lv, t, p in doc.get_toc():
        t = clean(t)
        if key == "wright" and re.match(r"(Wire Technology|Dedication)$", t): continue
        if p < 1 or not re.search(r"[A-Za-z]{3}", t) or re.search(r"[¿ßÆ]", t): continue
        if re.match(r"(index|subject index|e-index.*)$", t, re.I) and lv == 1: stop = min(stop, p); continue
        if re.match(SKIP, t, re.I) or p >= stop: continue
        if key == "schuler": lv -= 1
        if key == "bhaduri" and re.match(r"Mechanical (Properties|Working) of", t) and lv == 1: part = t; continue
        m = re.match(r"(?:Chapter )?(\d+)\.?\s+(.*)", t)
        heads.setdefault(p, []).append((lv, t, (int(m[1]), m[2]) if m and lv == 1 else None, part))
    first = min(heads)

    secs, sec, para, missed, chapno = [], None, [], [], (0, "Front matter")
    def flush():
        if para: sec["out"].append(join(para, vocab)); para.clear()
    def new(title, pg):
        nonlocal sec
        if sec: flush()
        sec = dict(chap=chapno, title=title, part=part_, p0=pg, p1=pg, out=[]); secs.append(sec)
    part_, capsz = "", None                           # capsz: type size of the caption just read
    for pg in range(first, stop):
        _, items, side, labels = pages[pg - 1]
        todo, fresh = list(heads.get(pg, [])), True
        mark = f"<!-- p. {prn[pg - 1] or '?'} (pdf {pg}) -->"
        def open_(h):
            nonlocal chapno, part_, fresh
            lv, t, ch, pt = h
            if lv == 1: chapno = ch or (None, t); part_ = pt; new("Overview" if ch else t, pg); fresh = True
            elif lv <= cfg["depth"]: new(t, pg); fresh = True
            else: flush(); sec["out"].append(("" if not fresh else mark + "\n\n") + "### " + t); fresh = False
        while todo and todo[0][0] == 1:                 # chapter openings start the page
            open_(todo.pop(0))
        # locate each heading's lines
        at, used = {}, set()
        for h in todo:
            want = norm(h[1]); best = None
            for i, it in enumerate(items):
                if i in used: continue
                acc, k = "", i
                while k < len(items) and k < i + 4 and len(acc) < len(want):
                    acc += norm(items[k][0]); k += 1
                    r = SequenceMatcher(None, acc, want).ratio() if abs(len(acc) - len(want)) < .35 * len(want) + 2 else 0
                    if r > .86 and (not best or r > best[0] + .02): best = (r, i, k)
            if best: at[best[1]] = (h, best[2]); used.update(range(best[1], best[2]))
            else: missed.append((pg, h[1]))
        lost = [h for h in todo if h not in [v[0] for v in at.values()]]
        for h in lost: open_(h)
        skip = 0; first_line, last = True, None
        for i, (t, ind, gap, wid, sz, bold, c) in enumerate(items):
            if i in at: open_(at[i][0]); skip = at[i][1]; continue
            if i < skip: continue
            if sec is None: continue
            if pg == sec["p0"] and sec["title"] == "Overview" and not sec["out"] and not para and (sz > cfg["size"] * 1.25 or norm(t) in norm(chapno[1]) or re.fullmatch(r"(Chapter )?\d+", t)): continue
            if fresh:
                if para: para.append(mark)
                else: sec["out"].append(mark)
                fresh = False
            sec["p1"] = pg
            if c == TABLE: flush(); sec["out"].append(t); last = None; first_line = False; continue
            cap = CAP.match(t) and (sz < cfg["size"] - .4 or bold)
            item = re.match(r"^(•|\(?[ivx]+\)|\(?\d{1,2}[.)]\s|[–■●])", t)
            if len(norm(t)) < 2 and not re.search(r"[=\d]", t) and not (sec["title"].startswith("Abb")): continue   # stray figure lettering
            if cap: flush(); para.append(t); last = None; capsz = sz
            elif cfg.get("bold") and wid < .95 and re.match(r"\d+(\.\d+){2,3}\.? [^a-z]", t) and not re.search(r"[.?]$", t) and " | " not in t:
                if i + 1 < len(items) and items[i + 1][5] and items[i + 1][4] == sz and not re.match(r"\d", items[i + 1][0]): t += " " + items[i + 1][0]; skip = i + 2
                flush(); sec["out"].append(f"**{t}**"); last = capsz = None
            elif is_eq(t): flush(); sec["out"].append("> " + t); last = None
            else:
                moved = first_line or gap == 99 or gap < 0           # top of a page or column
                cont = moved and para and not re.search(r"[.:?!]\W*$", re.sub(r" ?<!--.*?-->", "", para[-1]) or "x") and not item
                if cfg.get("split"):
                    if capsz and para and abs(sz - capsz) > .8 or re.match(r"[^\s=]{1,9}( °C)? ?= ", t): flush(); cont = False
                    capsz = None
                hang = last and (last[1] or abs(ind - last[0]) < 4)  # inside a list item, or same indent as before
                dent = 4 < ind < 25 and wid > .5 and not hang
                back = last and last[1] and ind < last[0] - 1        # text returns to the margin after a list item
                if not cont and (item or not moved and gap > 1.85 * sz or moved or dent or back or " | " in t or bold and len(t) < 90): flush()
                last = (ind, bool(item) or bool(last and last[1] and not back and para))
                para.append(re.sub(r"^[•■●]\s*", "- ", t))
                if bold and len(t) < 90 and wid < .95 and not t.endswith((",", "-")) and len(para) == 1 and i + 1 < len(items) and not items[i + 1][5]:
                    para[0] = f"**{t}**"; flush()
                elif " | " in t: flush()
            first_line = False
        if sec is None: continue
        extra = join([], vocab); buf = []
        for s in side:                                  # captions from the margin
            if CAP.match(s[0]) and buf: sec["out"].append(join(buf, vocab)); buf = []
            buf.append(s[0])
        if buf or labels:
            if fresh: flush(); sec["out"].append(mark)
            sec["p1"] = pg
        if buf: sec["out"].append(join(buf, vocab))
        labels = [x for x in labels if "Springer-Verlag Berlin" not in x]
        if labels: sec["out"].append("Figure text: " + "; ".join(labels))
    flush()

    out = d / "md"
    if out.exists(): shutil.rmtree(out)
    count, files = Counter(), 0
    for s in secs:
        if not any(not o.startswith("<!--") for o in s["out"]): continue
        num, name = s["chap"]
        pre = f"{num:02}" if num is not None else "90"
        head = f"Chapter {num}: {name}" if num else name
        q = out / slug(f"{pre}-{name}"); q.mkdir(parents=True, exist_ok=True)
        fn = q / f"{count[q]:02}-{slug(s['title'])}.md"; count[q] += 1; files += 1
        a, b = (prn[s[k] - 1] or "?" for k in ("p0", "p1"))
        ttl = s["title"].replace('"', "'")
        fn.write_text(f"---\ntitle: \"{ttl}\"\nchapter: \"{head}\"\npart: \"{s['part']}\"\npages: \"{a}-{b}\"\npdf_pages: \"{s['p0']}-{s['p1']}\"\n---\n\n"
                      f"# {s['title']} ({head})\n\n" + "\n\n".join(s["out"]) + "\n")
    print(f"{key}: {files} files, {len(count)} folders, pdf pages {first}-{stop - 1}; headings placed at page top: {len(missed)}")
    for m in missed[:12]: print("   ", *m)


if __name__ == "__main__":
    for k in sys.argv[1:] or BOOKS: convert(k)
