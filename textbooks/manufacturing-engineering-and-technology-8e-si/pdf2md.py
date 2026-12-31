#!/usr/bin/env python3
"""Split main.pdf (Kalpakjian & Schmid, 8e SI) into one Markdown file per section.

Usage: python3 pdf2md.py            # writes ./md/ next to this script
Tuned to this PDF's fonts: Palatino 10 = body, 8 = tables, 12/14.3 = headings,
Helvetica = running headers and figure labels, CM* = maths.
"""
from bisect import bisect_left as bisect
import re, shutil, sys, unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pymupdf
pymupdf.no_recommend_layout() if hasattr(pymupdf, "no_recommend_layout") else None

HERE = Path(__file__).resolve().parent
PDF, OUT = HERE / "main.pdf", HERE / "md"
CAP = re.compile(r"^\W*(Figure|Table)\s+(\d+|[IVX]+)\.\d+")
EQNO = re.compile(r"\((?:\d+|[IVX]+)\.\d+[a-z]?\)$")
FLAGS = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES


class G:  # glyph (or a synthetic run such as a rebuilt fraction)
    __slots__ = "x0 x1 y s f c".split()
    def __init__(g, x0, x1, y, s, f, c): g.x0, g.x1, g.y, g.s, g.f, g.c = x0, x1, y, s, f, c


def clean(t):
    t = "".join(unicodedata.normalize("NFKC", c) if "\ufb00" <= c <= "\ufb06" else c for c in t)
    t = t.replace("_{◦}", "°").replace("^{◦}", "°").replace("◦", "°").replace("\u00ad", "-").replace("¡", "<").replace("¿", ">")
    t = re.sub(r"(?<![\d,] )\b(\d{1,3}), (?=000\b)", r"\1,", t)
    return re.sub(r"[ \t\u00a0]+", " ", t).strip()


def line_text(gs, base_y, size, bold=True):
    """Glyphs of one line -> text with _{sub}/^{sup} and **bold**."""
    out, prev, mode, b = [], None, "", False
    def close():
        nonlocal mode
        if mode: out.append("}"); mode = ""
    for g in sorted(gs, key=lambda g: g.x0):
        m = ""
        if g.s <= size * .8 and g.c.strip():
            m = "_" if g.y > base_y + .8 else "^" if g.y < base_y - .8 else ""
        gb = bold and "Bold" in g.f
        if not g.c.strip():
            m, gb = "", b
        if m != mode: close()
        if gb != b: out.append("**"); b = gb
        if prev and g.c.strip() and g.x0 - prev.x1 > .2 * size:
            out.append(" | " if g.x0 - prev.x1 > 12 else " ")
        if m and not mode: out.append(m + "{"); mode = m
        out.append(g.c); prev = g if g.c.strip() else prev
    close()
    if b: out.append("**")
    t = clean("".join(out))
    t = re.sub(r"([_^])\{(\w)\}", r"\1\2", t)
    t = re.sub(r"\*\*(\s*)\*\*", r"\1", t)
    return re.sub(r"  +", " ", re.sub(r"\*\*(\s*)(.+?)(\s*)\*\*", r"\1**\2**\3", t)).strip()


def build_lines(gs, rules):
    """Cluster glyphs into lines, first folding fractions and roots into runs."""
    gs = list(gs)
    inky = sorted({round(g.y, 1) for g in gs if g.c.strip()})
    near = lambda a, b: bisect(inky, b) > bisect(inky, a)
    for r in sorted(rules, key=lambda r: r.width):
        if not near(r.y0 + 4, r.y0 + 15): continue   # figure strokes, borders
        inside = lambda g: r.x0 - 1.5 <= (g.x0 + g.x1) / 2 <= r.x1 + 1.5
        rad = [g for g in gs if g.c == "√" and abs(g.x1 - r.x0) < 2.5 and -3 < g.y - r.y0 < 14]
        den = [g for g in gs if inside(g) and 4 < g.y - r.y0 < 15 and g not in rad]
        num = [g for g in gs if inside(g) and 0 < r.y0 - g.y < 11 and g not in rad]
        if rad and den:
            y = Counter(round(g.y, 1) for g in den if g.s > 7.5 or len(den) < 3).most_common(1)
            y = y[0][0] if y else den[0].y
            new = G(rad[0].x0, r.x1, y, 10, "math", re.sub(r"([,.;]?)$", r")\1", "√(" + line_text(den, y, 10, False), count=1))
            gone = {id(g) for g in rad + den}
        elif num and den and any(g.c.strip() for g in num) and any(g.c.strip() for g in den):
            ys = {round(g.y) for g in num}
            spill = [g for g in gs if g.c.strip() and round(g.y) in ys and not inside(g)
                     and (0 <= r.x0 - g.x1 < 3 or 0 <= g.x0 - r.x1 < 3)]
            if spill: continue          # an over-bar or underline inside running text
            part = []
            for p in (num, den):
                y, s = Counter((round(g.y, 1), g.s) for g in p if g.c.strip()).most_common(1)[0][0]
                big = max(g.s for g in p); y = next(g.y for g in p if g.s == big and g.c.strip()) if any(g.s == big and g.c.strip() for g in p) else y
                t = line_text(p, y, big, False)
                simple = r"[\w.,]+" if p is num else r"[\d.,]+|[^\W\d](_(\w|\{\w+\}))?"
                part.append(t if re.fullmatch(simple, t) else f"({t})")
            new = G(r.x0, r.x1, r.y0 + 2.5, 10, "math", "/".join(part))
            gone = {id(g) for g in num + den}
        else:
            continue
        gs = [g for g in gs if id(g) not in gone] + [new]
    ink = [g for g in gs if g.c.strip()]
    lines = []                          # [baseline, size, glyphs]
    for g in sorted((g for g in ink if g.s > 7.6 and "CMEX" not in g.f), key=lambda g: g.y):
        for l in lines[-3:]:
            if abs(l[0] - g.y) < 2.2: l[2].append(g); break
        else: lines.append([g.y, g.s, [g]])
    for l in lines:
        l[0], l[1] = Counter((round(g.y, 2), g.s) for g in l[2]).most_common(1)[0][0]
    placed = {id(g) for l in lines for g in l[2]}
    for g in sorted((g for g in gs if id(g) not in placed), key=lambda g: ("CMEX" not in g.f, g.x0)):
        if "CMEX" in g.f:               # big delimiters hang from the top of the line
            if not g.c.strip() and g.c == " ": continue
            c = [l for l in lines if -4 < l[0] - g.y < 24]
            if not c: continue
            l = min(c, key=lambda l: abs(l[0] - g.y - 10))
        else:
            c = [l for l in lines if abs(l[0] - g.y) < 7 and
                 (not g.c.strip() or any(-1 < g.x0 - h.x1 < 12 or -1 < h.x0 - g.x1 < 6 for h in l[2]))]
            if not c and g.c.strip():       # exponent on a big closing bracket
                c = [l for l in lines if 0 < l[0] - g.y < 18 and
                     any((h.c in ")]}" and "CMEX" in h.f or h.y == g.y) and -1 < g.x0 - h.x1 < 3 for h in l[2])]
            if not c:
                if g.c.strip(): lines.append([g.y, g.s, [g]])
                continue
            l = min(c, key=lambda l: abs(l[0] - g.y))
        l[2].append(g)
    return sorted(lines, key=lambda l: l[0])


def edges(vals, tol=3):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > tol: out.append(v)
    return out


def table_md(gs, rules):
    """Tables are drawn as thick coloured stripes: their ends give columns, their edges rows."""
    lines = with_spaces(gs)
    thick = [(r, w) for r, w in rules if w > 5]
    cols = edges([x for r, _ in thick for x in (r.x0, r.x1)])
    if len(cols) < 3:
        return "```text\n" + "\n".join(line_text(l[2], l[0], l[1], False) for l in lines) + "\n```"
    cuts = edges([y for r, w in thick for y in (r.y0 - w / 2, r.y0 + w / 2)], 2)
    rows = {}
    for y, size, lg in lines:
        band = sum(c < y - size * .3 for c in cuts)
        cells, run = [[] for _ in cols[1:]], []
        end = 0
        for g in sorted(lg, key=lambda g: g.x0) + [None]:
            if g and not g.c.strip():
                if run: run.append(g)
                continue
            if run and (g is None or g.x0 - end > 4.5):
                k = min(max(sum(c <= run[0].x0 + 1 for c in cols) - 1, 0), len(cells) - 1)
                cells[k] += run; run = []
            if g: run.append(g); end = g.x1
        dst = rows.setdefault(band, [[] for _ in cells])
        for d, c in zip(dst, cells):
            if c: d.append(line_text(c, y, size, False).replace(" | ", " "))
    rows = [[join_lines(c).replace("|", "/") for c in r] for _, r in sorted(rows.items())]
    fmt = lambda r: "| " + " | ".join(r) + " |"
    return "\n".join([fmt(rows[0]), "|" + "---|" * len(rows[0])] + [fmt(r) for r in rows[1:]])


def with_spaces(gs):
    return build_lines(gs, [])


VOCAB = Counter()
def join_lines(ls):
    out = ""
    for t in ls:
        if not out: out = t; continue
        a, b = re.search(r"([A-Za-z]+)-(\**)$", out), re.match(r"(\**)([a-z]+)", t)
        if a and b:
            whole, hy = (a[1] + b[2]).lower(), f"{a[1]}-{b[2]}".lower()
            stem = out[:a.end(1)]
            keep = VOCAB[hy] > VOCAB[whole]
            mid = "" if a[2] and b[1] else a[2] + b[1]
            out = stem + ("-" if keep else "") + mid + t[b.end(1):]
        else: out += " " + t
    return re.sub(r"\*\* \*\*", " ", out)


BIG = [("radical", "√"), ("parenleft", "("), ("parenright", ")"), ("bracketleft", "["), ("bracketright", "]"),
       ("braceleft", "{"), ("braceright", "}"), ("summation", "Σ"), ("integral", "∫"), ("product", "Π"), ("bar", "|")]
def big_glyphs(page):
    """CMEX (big delimiter) character codes -> real symbols, from the font's Encoding."""
    out = {}
    for f in page.get_fonts():
        if "CMEX" not in f[3]: continue
        m = re.search(r"/Encoding (\d+) 0 R", DOC.xref_object(f[0]))
        code = 0
        for tok in re.findall(r"/?[\w.]+", DOC.xref_object(int(m[1])).split("[")[1].split("]")[0]) if m else []:
            if tok[0] != "/": code = int(tok); continue
            out[code] = next((c for n, c in BIG if tok[1:].startswith(n)), ""); code += 1
    return out


def parse(pno):
    """One page -> text items and floats; sideways text (landscape tables) becomes floats."""
    page = DOC[pno]
    blocks = page.get_text("rawdict", flags=FLAGS)["blocks"]
    n = sum(len(x["chars"]) for b in blocks for l in b.get("lines", []) if l["dir"][1] < -.9
            for x in l["spans"] if "Helvetica" not in x["font"])
    items, floats = parse_side(page, blocks, pno, False)
    if n > 60:
        it, fl = parse_side(page, blocks, pno, True)
        floats += [("float", 9999, f[2]) for f in fl]
        if it: floats.append(("float", 9999, f"(p. {pno}, sideways)\n\n```text\n" + "\n".join(i[2].replace("**", "") for i in it) + "\n```"))
    return pno, items, floats


def parse_side(page, blocks, pno, side):
    gs, labels, big = [], [], big_glyphs(page)
    H = page.rect.height
    for b in blocks:
        for l in b.get("lines", []):
            if (l["dir"][1] < -.9) != side: continue
            for s in l["spans"]:
                f = s["font"].split("+")[-1]
                if side:
                    for c in s["chars"]:
                        gs.append(G(H - c["bbox"][3], H - c["bbox"][1], c["origin"][0], round(s["size"], 1), f, c["c"]))
                    continue
                if l["bbox"][1] < 88 and (f.startswith("Helvetica") or l["bbox"][1] < 84): continue
                if f.startswith(("Helvetica", "MathematicalPi", "Arial")):
                    labels.append((s["bbox"], "".join(c["c"] for c in s["chars"]))); continue
                if "CMEX" in f:
                    for c in s["chars"]: c["c"] = big.get(ord(c["c"]), c["c"]) or " "
                for c in s["chars"]:
                    if 60 < c["bbox"][0] < 560 and 60 < c["origin"][1] < 770:
                        gs.append(G(c["bbox"][0], c["bbox"][2], c["origin"][1], round(s["size"], 1), f, c["c"]))
    rules = []
    for w in page.get_cdrawings():
        for it in w["items"]:
            r, wd = None, w.get("width") or 0
            if it[0] == "l": it = ("l", pymupdf.Point(it[1]), pymupdf.Point(it[2]))
            elif it[0] == "re": it = ("re", pymupdf.Rect(it[1]))
            else: continue
            if side:
                if it[0] == "l" and abs(it[1].x - it[2].x) < .3:
                    r = pymupdf.Rect(H - max(it[1].y, it[2].y), it[1].x, H - min(it[1].y, it[2].y), it[1].x)
            elif it[0] == "l" and abs(it[1].y - it[2].y) < .3:
                r = pymupdf.Rect(min(it[1].x, it[2].x), it[1].y, max(it[1].x, it[2].x), it[1].y)
            elif it[0] == "re" and it[1].height < 1.2: r = pymupdf.Rect(it[1])
            if r and r.width > 3.5 and 60 < r.x0 < (740 if side else 560) and r.y0 > 60: rules.append((r, wd))
    rules = list({tuple(round(v, 1) for v in (*r, w)): (r, w) for r, w in rules}.values())
    # Captions and table bodies
    raw = build_lines(gs, [])
    floats, used = [], set()
    for i, l in enumerate(raw):
        t = line_text(l[2], l[0], l[1])
        if not (t.startswith("**") and CAP.match(t)): continue
        cap, last, j = [l], l[0], i + 1
        while j < len(raw) and raw[j][0] - last < 14.5 and raw[j][1] > 8.5 and not CAP.match(line_text(raw[j][2], 0, 99)):
            cap.append(raw[j]); last = raw[j][0]; j += 1
        text = join_lines([line_text(c[2], c[0], c[1]) for c in cap])
        lo, hi = l[0] - 9, last + 3
        used |= {id(g) for g in gs if lo < g.y < hi}
        if "Table" in t[:9]:
            tl, prev = [], last
            # Prefer the drawn stripes for the extent; fall back to the 8 pt text.
            end, nthick = last + 6, 0
            for q, w in sorted(rules, key=lambda x: x[0].y0 - x[1] / 2):
                if q.y0 > last and q.y0 - w / 2 - end < 60 and q.width > 12 and (w > 5 or nthick):
                    end = max(end, q.y0 + w / 2); nthick += w > 5
            if nthick >= 3:
                while j < len(raw) and raw[j][0] < end: tl.append(raw[j]); prev = raw[j][0]; j += 1
            while j < len(raw) and raw[j][1] <= 9.2 and raw[j][0] - prev < 45:
                tl.append(raw[j]); prev = raw[j][0]; j += 1
            if tl:
                y0, y1 = last + 3, prev + 4
                tg = [g for g in gs if y0 < g.y < y1]
                used |= {id(g) for g in tg}
                text += "\n\n" + table_md(tg, [x for x in rules if y0 - 9 < x[0].y0 < y1 + 9])
                rules = [x for x in rules if not y0 - 2 < x[0].y0 < y1 + 4]
        else:
            seen = []
            for bb, s in sorted(labels, key=lambda x: (round(x[0][1] / 6), x[0][0])):
                s = clean(s)
                if bb[1] < l[0] and re.search(r"[A-Za-z]{3}", s) and s not in seen: seen.append(s)
            if seen: text += "\n\nFigure labels: " + "; ".join(seen)
            labels = [x for x in labels if x[0][1] >= l[0]]
        floats.append(("float", l[0], re.sub(r"^(\*\*.*?\*\*)", rf"\1 (p. {pno})", text, count=1)))
    rest = [g for g in gs if id(g) not in used]
    items = []
    for y, s, lg in build_lines(rest, [r for r, w in rules if r.width < 400 and w < 3]):
        ink = [g for g in lg if g.c.strip()]
        if not ink: continue
        x0, x1 = min(g.x0 for g in ink), max(g.x1 for g in ink)
        bold = all("Bold" in g.f for g in ink)
        if s > 11.5 and bold:
            items.append(("h1" if s > 18 else "h2" if s > 13.5 else "h3", y, line_text(lg, y, s, False).replace(" | ", " "), x0)); continue
        t = line_text(lg, y, s)
        math = any(g.f.startswith("CM") or g.f == "math" for g in ink)
        if (math and x0 > 135) or (EQNO.search(t) and x1 > 530 and x0 > 110): items.append(("eq", y, t.replace(" | ", "  "), x0))
        elif s <= 9.2: items.append(("small", y, t, x0))
        else: items.append(("body", y, t, x0))
    return items, floats


def init():
    global DOC
    DOC = pymupdf.open(PDF)
def words(pno):
    c = Counter()
    for ln in DOC[pno].get_text(flags=pymupdf.TEXTFLAGS_TEXT).splitlines():
        c.update(re.findall(r"[a-z]+(?:-[a-z]+)*", clean(ln).lower().rstrip("-")))
    return c
def init2(v):
    init(); VOCAB.update(v)
def slug(s): return re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-.")[:70]


def main():
    init()
    toc = DOC.get_toc()
    stop = next(p for l, t, p in toc if l == 1 and t.strip().lower() == "index")
    starts, part = {}, ""
    for l, t, p in toc:
        if l == 1 and t.startswith("Part "): part = t
        if t.startswith("Chapter ") or t == "General Introduction": starts[p] = (t, part)
    first = min(starts)
    # The book itself misprints Chapter 35's title as a copy of Chapter 34's.
    for p, (t, part) in list(starts.items()):
        if t.startswith("Chapter 35."): starts[p] = ("Chapter 35. Engineering Metrology and Instrumentation", part)
    pages = range(first - 1, stop - 1)
    with ProcessPoolExecutor(9, initializer=init) as ex:
        for c in ex.map(words, pages, chunksize=8): VOCAB.update(c)
    with ProcessPoolExecutor(9, initializer=init2, initargs=(VOCAB,)) as ex:
        parsed = list(ex.map(parse, pages, chunksize=8))

    if OUT.exists(): shutil.rmtree(OUT)
    secs, sec, chap = [], None, None
    para, pend, last = [], [], None
    def flush():
        nonlocal para
        if para: sec["out"].append(join_lines(para)); para = []
        if sec and pend: sec["out"] += pend; pend.clear()
    def new(title, pg):
        nonlocal sec
        sec = dict(chap=chap, title=title, p0=pg, p1=pg, out=[]); secs.append(sec)
    for pno, items, floats in parsed:
        pg = pno + 1
        if pg in starts:
            if sec: flush()
            chap = starts[pg]; new("Overview", pg)
        mark, fresh, prev_y = f"<!-- p. {pno} (pdf {pg}) -->", True, None
        fl = list(floats)
        for kind, y, t, x0 in items:
            while fl and fl[0][1] < y: pend.append(fl.pop(0)[2])
            if kind == "h1": continue
            if kind == "h2":
                if last and last[0] == "h2" and last[1] == pg and y - last[2] < 20:
                    sec["title"] += " " + t; last = ("h2", pg, y, x0); continue
                flush(); new(t, pg); sec["out"].append(mark); fresh = False; last = ("h2", pg, y, x0); prev_y = y; continue
            if fresh:
                if para: para.append(mark)
                else: sec["out"].append(mark)
                fresh = False; first_line = True
            else: first_line = False
            sec["p1"] = pg
            if kind == "h3":
                if last and last[0] == "h3" and last[1] == pg and y - last[2] < 17: sec["out"][-1] += " " + t
                else: flush(); sec["out"].append("### " + t)
            elif kind == "eq":
                flush(); sec["out"].append("> " + t)
            else:
                gap = prev_y is not None and y - prev_y > 14.2
                item = re.match(r"^(•|\*\*\d+\.\d+\.\*\*|\d{1,2}\.\s)", t)
                if sec["title"].startswith("Key Terms"):
                    para += [x.strip() + ";" for x in t.replace("**", "").split(" | ")]; last = (kind, pg, y, x0); prev_y = y; continue
                if sec["title"].startswith("Bibliography"):
                    if x0 < 80: flush()
                elif item or gap or (86 < x0 < 97 and not (last and last[0] == "body" and abs(last[3] - x0) < 2) and not (para and para[0].startswith("- "))) or (last and last[0] in ("h3", "h2")) and not first_line: flush()
                para.append(re.sub(r"^•\s*", "- ", t))
            last = (kind, pg, y, x0); prev_y = y
        if sec:
            pend += [f[2] for f in fl]
            if fl: sec["p1"] = pg
    flush()

    count = Counter()
    for s in secs:
        if not "".join(s["out"]).strip(): continue
        ch, part = s["chap"]
        m = re.match(r"Chapter (\d+)\. (.*)", ch)
        num, cname = (f"{int(m[1]):02}", m[2]) if m else ("00", ch)
        d = OUT / f"{num}-{slug(cname)}"; d.mkdir(parents=True, exist_ok=True)
        count[ch] += 1
        fn = d / f"{count[ch] - 1:02}-{slug(s['title'])}.md"
        head = f"Chapter {int(num)}: {cname}" if m else ch
        fm = f"---\ntitle: \"{s['title']}\"\nchapter: \"{head}\"\npart: \"{part}\"\npages: \"{s['p0'] - 1}-{s['p1'] - 1}\"\npdf_pages: \"{s['p0']}-{s['p1']}\"\n---\n\n"
        body = "\n\n".join(s["out"])
        fn.write_text(fm + f"# {s['title']} ({head})\n\n{body}\n")
        s["file"] = fn
    print(f"{sum(1 for s in secs if 'file' in s)} files, {len(count)} chapters, {len(parsed)} pages")
    return parsed, secs, toc

if __name__ == "__main__":
    main()
