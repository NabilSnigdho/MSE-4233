#!/usr/bin/env python3
"""Turn MinerU's JSON for a scanned textbook into one Markdown file per section.

Usage: python3 textbooks/mineru2md.py [dieter|altan|wusatowski ...]     # default: all
Reads <book>/parts/MinerU_part-*.json, writes <book>/md/. Section boundaries come from the
PDF's bookmarks (Wusatowski has none: from its numbered headings); text, LaTeX and tables from MinerU.
Figures link to parts/images/<file>, saved from MinerU's CDN by hand: nothing regenerates that folder.
"""
import json, os, re, shutil, sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
import pymupdf

HERE = Path(__file__).resolve().parent
VOCAB = Counter()
CAP = re.compile(r"^\W*(Figure|Fig\.|Table)\s*[A-Z\d]", re.I)
# lost: captions MinerU swallowed into the picture; keyed by PDF page, all at the top of the page.
# head: a numbered section heading. pages: printed numbers the page headers do not give.
# chapters: {pdf page: title} for a PDF without bookmarks. front: file-number prefix of unnumbered chapters.
# plates: the book has unnumbered plates between numbered pages. halves: the caption of a table printed
# across two facing pages, keyed by the left PDF page.
BOOKS = {
    "dieter": dict(
        dir="mechanical-metallurgy", pdf="mechanical-metallurgy.pdf", head=r"\W*(\d+)\s*[-.–—]\s*(\d+)\b", sep="-", stop="Name Index", depth=9,
        parts=[(1, "Part 1: Mechanical Fundamentals"), (4, "Part 2: Metallurgical Fundamentals"),
               (7, "Part 3: Applications to Materials Testing"), (15, "Part 4: Plastic Forming of Metals")],
        lost={
            307: "Figure 8-9 Illustration of diffuse necking and localized necking in a sheet tensile specimen.",
            309: "Figure 8-10 (a) Geometry of necked region; (b) stresses acting on element at point O.",
            378: "Figure 11-11 Dugdale's model of plastic zone.",
            669: "Figure 20-2 Progressive piercing and blanking die.",
        }),
    "altan": dict(
        dir="sheet-metal-forming-fundamentals", pdf="main.pdf", head=r"\W*(\d+)\.(\d+(?:\.\d+)*)\b", sep=".", stop=238, depth=2, parts=[], lost={},
        pages={222: "ix", 223: "x", 224: "xi", 225: "xii", 226: "xiii", 227: 221}),
    "wusatowski": dict(
        dir="fundamentals-of-rolling", pdf="main.pdf", head=r"\W*(\d+)\.(\d+(?:\.\d+)*)\.", sep=".", stop=701, depth=9, parts=[], lost={1: "Fundamentals of Rolling"},
        plates=True, pages={1: None, 2: None, 3: None, 4: "x", 5: "xi"},
        chapters={1: "Front Matter", 6: "1. Phenomena Occurring During Plastic Working of Metals",
                  26: "2. Fundamental Principles of Plastic Working of Metals", 76: "3. Fundamentals of Rolling Processes",
                  211: "4. Roll Pressure, Torque, Work, and Power in Rolling", 397: "5. Rolls and Their Permissible Loading",
                  492: "6. Hot Rolling with Heavy Draughts", 513: "7. Principles of Roll Pass Design",
                  680: "Appendices", 682: "References", 690: "Index"},
        sections={4: ["Foreword"], 5: ["Preface"], 680: ["Appendix 1"], 681: ["Appendix 2"]},
        front={"Front Matter": "00", "Appendices": "91", "References": "92", "Index": "93"},
        halves={
            164: "Table 3.17 Variation of coefficients of deformation and of speed along arc of contact, measured from specimen No. 2",
            324: "Table 4.14 Work of acceleration due to dynamic torque, and idling motor power, for various rolling mills [87]",
            416: "Table 5.7 Pass schedule for rolling of 575×575 mm ingots to 210×188 mm blooms [103]",
            482: "Table 5.16 Results of measurements carried out on a 1000 mm blooming mill",
            488: "Table 5.19 Calculation of a pass schedule for a 1000 mm blooming mill, ingot 5 t, 530×1900 mm, bloom 230×130 mm",
            602: "Table 7.11 Areas, dimensions and deformation coefficients of sections",
            616: "Table 7.12 Calculation of I-beam 80 section",
            626: "Table 7.16 Data for Fig. 7.81",
        }),
}


def tidy(tex):
    tex = re.sub(r"\s*([_^])\s*", r"\1", tex)
    tex = re.sub(r"\s*([{}])\s*(?=[{}_^])", r"\1", tex)
    tex = re.sub(r"(?<=\d) ?\. ?(?=\d)", ".", tex)      # MinerU spaces out digits: 0. 0 8
    tex = re.sub(r"(?<=\d) (?=\d)", "", tex)
    return re.sub(r"(\\[a-zA-Z]+) \{", r"\1{", tex).strip()


def render(lines, mark=None):
    """Spans -> text. `mark` goes where a paragraph crosses onto the next page."""
    out, crossed = "", False
    for ln in lines:
        for i, s in enumerate(ln["spans"]):
            if s.get("cross_page") and not crossed:
                crossed = True
                if mark: out = out.rstrip() + f" {mark} "
            c = s.get("content", "")
            if s["type"] == "inline_equation":
                c = tidy(c)
                n = re.fullmatch(r"\^\{?([\d,\s]+|[*†‡])\}?", c)
                c = f"^{n[1].strip()}" if n else f"${c}$"
            elif s["type"] == "interline_equation": c = re.sub(r"\\tag\{(?:Eq)? ?(\d+\.\d+)\}", r"\\tag{Eq \1}", f"$${tidy(c)}$$")
            if i == 0 and out and not out.endswith((" ", "-")): out += " "
            out += c
    out = re.sub(r"\$ (?=[.,;:)])", "$", out).replace("( $", "($")
    return re.sub(r"[ \t]+", " ", out).strip()


def unwrap(t):
    """For parts MinerU read without OCR: undo line-end hyphens and split numbers (12.1 0 -> 12.10)."""
    def dehyph(m):
        a, b = m[1], m[2]
        return a + b if VOCAB[(a + b).lower()] >= VOCAB[(a + "-" + b).lower()] and (VOCAB[(a + b).lower()] or not VOCAB[b.lower()] or not VOCAB[a.lower()]) else m[0]
    t = re.sub(r"\b([A-Za-z]{2,})-([a-z]{2,})\b", dehyph, t)
    t = re.sub(r"\b(\d+\.[12]) (\d)(?!\d)", r"\1\2", t)
    return re.sub(r"\bFig\. ?(\d+)[-.](\d+)(?=([A-Z])?)", lambda m: f"Fig. {m[1]}.{m[2]}" + (" " if m[3] else ""), t)


def poor(html):
    """True if the text of a table loses content: no text, drawings in the cells, or mostly blank cells."""
    cells = re.findall(r"<td[^>]*>(.*?)</td>", html, re.S)
    return not cells or "<img" in html or sum(not c.strip() for c in cells) > len(cells) / 2


def table(html):
    html = re.sub(r"<img[^>]*>", "", html)      # drawings in cells: the picture of the whole table is linked instead
    return re.sub(r"<eq>(.*?)</eq>", lambda m: f"${tidy(m[1])}$", html, flags=re.S)


def slug(s): return re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-.")[:70]
def close(a, b): return SequenceMatcher(None, norm(a), norm(b)).ratio() > .85
def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())


def heading(t):
    """Wusatowski sets level-3 headings in capitals; give them the case of the level-2 ones."""
    if t.upper() != t: return t.replace("Strain-bardening", "Strain-hardening")
    small = {"a", "an", "and", "by", "during", "for", "from", "in", "of", "on", "or", "the", "to", "when", "with"}
    w = [x.lower() if x.lower() in small and i else x if re.match(r"[A-Z]\.$", x) else re.sub(r"(?<![A-Z'])([A-Z])([A-Z']+)", lambda m: m[1] + m[2].lower(), x)
         for i, x in enumerate(re.sub(r"\b([A-Z])\.(?=[A-Z]{2})", r"\1. ", t).split())]
    return " ".join(w).replace("Mccrum", "McCrum").replace("Radi ", "Radii ").replace("-Beam", "-beam")


def bookmarks(pages, cfg):
    """The table of contents of a PDF without one: chapters by hand, sections from the numbered headings."""
    toc = []
    for i, p in enumerate(pages, 1):
        if i in cfg["chapters"]: toc.append((1, cfg["chapters"][i], i))
        toc += [(2, t, i) for t in cfg["sections"].get(i, [])]
        for b in p["para_blocks"]:
            m = re.match(cfg["head"] + r"\s*(.+)", render(b["lines"])) if b["type"] == "title" else None
            if m: toc.append((m[2].count(".") + 2, f"{m[1]}.{m[2]} {heading(m[3])}", i))
    return toc


def plate_pages(pages, fixed):
    """Printed number of each page where unnumbered plates push the offset up. Unread numbers are filled in
    only if the count fits; a plate becomes "after 454"."""
    raw = {}
    for i, p in enumerate(pages, 1):
        t = [render(b["lines"]).strip(". ") for b in p["discarded_blocks"] if b["type"] == "page_number"]
        if t and t[0].isdigit(): raw[i] = int(t[0])
    ks = sorted(raw)
    good = [k for a, k, b in zip([None] + ks, ks, ks[1:] + [None])        # misread: agrees with neither neighbour
            if any(o and k - raw[k] == o - raw[o] for o in (a, b)) or a and b and raw[a] < raw[k] < raw[b]]
    res = [raw.get(i) if i in good else None for i in range(1, len(pages) + 1)]
    for a, b in zip(good, good[1:]):
        for k in range(a + 1, b):
            if raw[b] - raw[a] == b - a: res[k - 1] = raw[a] + k - a
            elif raw[b] - raw[a] == 1: res[k - 1] = f"after {raw[a]}"
            else: print(f"no printed page number for pdf {k}, between {raw[a]} and {raw[b]}")
    for pg, n in fixed.items(): res[pg - 1] = n
    return res


FIG = re.compile(r"\W*(Fig(?:ure|\.)) ?([A-Z]?\d[\d.-]*\w?)", re.I)


def figure_labels(blocks, lost=""):
    """Label for each picture: its own caption, else that of the figure it is a panel of (the next caption
    on the page, or the last one). `lost`: a caption MinerU missed at the top of the page."""
    own = []
    for b in blocks:
        ts = [render(x["lines"]) for x in b.get("blocks", [b]) if x.get("lines") and not x["type"].endswith("_body")]
        if b["type"] == "table": ts = []
        elif b["type"] == "text": ts = [t for t in ts if re.match(r"\W*Fig(ure|\.) ?\d[\d.-]*\d\w?\.? +[A-Z(]", t)]
        own.append([f"{m[1].capitalize()} {m[2].strip('.-')}" for m in map(FIG.match, ts) if m])
    pics = [i for i, b in enumerate(blocks) if b["type"] in ("image", "chart")]
    for k, i in enumerate(pics):              # side by side, both captions under the last picture: deal them out
        n = len(own[i])
        if n > 1 and k >= n - 1 and not any(own[j] for j in pics[k - n + 1:k]):
            for j, c in zip(pics[k - n + 1:k + 1], own[i]): own[j] = [c]
    own = [", ".join(o) for o in own]
    m = FIG.match(lost)
    near = {i: own[i] or next(filter(None, own[i + 1:]), None) or next(filter(None, reversed(own[:i])), None)
            or (f"{m[1]} {m[2]}" if m else None) for i in pics}
    alone = Counter(near.values())            # one picture whose caption MinerU took for body text is not a panel
    return [f"{near[i]} (part)" if near.get(i) and not own[i] and alone[near[i]] > 1 else near.get(i) or "Figure" for i in range(len(blocks))]


def printed_pages(pages, fixed):
    """Printed number of each page: OCRed numbers, smoothed by the offset of their neighbours."""
    raw = []
    for i, p in enumerate(pages):
        t = [render(b["lines"]) for b in p["discarded_blocks"] if b["type"] == "page_number"]
        for b in p["discarded_blocks"] + p["para_blocks"]:        # Altan: "58 / Sheet Metal ..." or "Chapter 8: ... / 113"
            if b["type"] in ("header", "title"): t += re.findall(r"^(\d[\d ]*?) ?/|/ ?(\d[\d ]*)$", render(b["lines"]))
        t = ["".join(x).replace(" ", "") for x in t]
        n = int(t[0]) if t and t[0].isdigit() else None
        raw.append(i + 1 - n if n and 0 < i + 1 - n < 25 else None)
    res = []
    for i in range(len(pages)):
        near = Counter(o for o in raw[max(0, i - 4):i + 5] if o is not None)
        o = raw[i] if raw[i] is not None and near[raw[i]] > 1 else near.most_common(1)[0][0] if near else None
        res.append(i + 1 - o if o is not None and i + 1 > o else None)
    for pg, n in fixed.items(): res[pg - 1] = n
    return res


def main(key):
    cfg = BOOKS[key]; here = HERE / cfg["dir"]; PDF, PARTS, OUT = here / cfg["pdf"], here / "parts", here / "md"
    pages = []
    newest = {}                               # a part run again: names end in a timestamp, so the last one wins
    for f in sorted(PARTS.glob("MinerU_part-*.json")): newest[f.name.split("__")[0]] = f
    for f in newest.values():
        j = json.loads(f.read_text())
        for p in j["pdf_info"]: p["raw"] = not j.get("_ocr_enable", True)
        pages += j["pdf_info"]
    doc = pymupdf.open(PDF)
    VOCAB.clear()
    if any(p["raw"] for p in pages):          # words as the PDF spells them, line-end fragments left out
        for p in doc: VOCAB.update(re.findall(r"[a-z]+(?:-[a-z]+)*(?![a-z]*-\s)", p.get_text().lower()))
    assert len(pages) == len(doc), f"{len(pages)} MinerU pages, {len(doc)} PDF pages"
    prn = (plate_pages if cfg.get("plates") else printed_pages)(pages, cfg.get("pages", {}))
    chapters, sections, level = {}, {}, {}
    toc = bookmarks(pages, cfg) if "chapters" in cfg else doc.get_toc()
    stop = cfg["stop"] if isinstance(cfg["stop"], int) else next(p for _, t, p in toc if t == cfg["stop"])
    for lv, t, p in toc:
        t = t.strip()
        if p >= stop or not re.search(r"[A-Za-z]{3}", t): continue
        if lv == 1 and t not in ("Preface", "Table of Contents"): chapters[p] = t
        elif lv > 1: sections.setdefault(p, []).append(t); level[t] = lv

    secs, sec, chap, missed = [], None, None, []
    def mk(pg): return f"<!-- p. {prn[pg - 1] or '?'} (pdf {pg}) -->"
    def over(pg):
        """The page a paragraph runs on to: plates in between have no emptied text block."""
        gone = lambda p: any(b["type"] == "text" and x.get("lines_deleted") for b in pages[p - 1]["para_blocks"] for x in b.get("blocks", [b]))
        return next((p for p in range(pg + 1, min(pg + 5, len(pages) + 1)) if gone(p)), pg + 1) if cfg.get("plates") and pg < len(pages) else min(pg + 1, len(pages))
    def new(title, pg):
        nonlocal sec
        sec = dict(chap=chap, title=title, p0=pg, p1=pg, out=[]); secs.append(sec)

    nprob, nimg, lostimg = 0, 0, []
    halves = cfg.get("halves", {})
    for pg in range(min(chapters), stop):
        page = pages[pg - 1]
        blocks = page["para_blocks"]
        text0 = " ".join(render(b["lines"]) for b in blocks if "lines" in b)
        if re.match(r"\W*PART\b", text0) and len(text0) < 120: continue   # part divider
        start = pg in chapters
        if start: chap = chapters[pg]; new("Overview", pg)
        todo, fresh = list(sections.get(pg, [])), True
        problems = chap.startswith("B. ")
        def put(t):
            nonlocal fresh, nprob
            if not t: return
            if page["raw"] and "$$" not in t: t = unwrap(t)
            m = re.match(r"(\d+)-1\b", t) if problems else None
            if m and int(m[1]) == nprob + 1:
                nprob += 1; new(f"Problems for Chapter {nprob}", pg); fresh = True
            if fresh: sec["out"].append(mk(pg)); fresh = False
            sec["out"].append(t); sec["p1"] = pg
        def picture(x, label):
            """Link to the saved image. The files sit in md/<chapter>/, two levels below the book's folder."""
            nonlocal nimg
            for s in (s for l in x["lines"] for s in l["spans"] if s.get("image_path")):
                f = PARTS / "images" / s["image_path"].rsplit("/", 1)[-1]
                if not f.is_file(): lostimg.append((pg, f.name)); continue
                nimg += 1; put(f"![{label}]({os.path.relpath(f, OUT / 'chapter')})")
        if pg in cfg["lost"]: put(f"**{cfg["lost"][pg]}**")
        for b, label in zip(blocks, figure_labels(blocks, cfg["lost"].get(pg, ""))):
            k = b["type"]
            if k == "table" and any(x.get("lines_deleted") for x in b["blocks"]): sec["p1"] = pg    # merged into the page before
            if k in ("image", "chart", "table", "code"):
                half = next((c for p, c in halves.items() if p in (pg, pg - 1)), None) if k == "table" else None
                if half: put(f"**{half} ({'left half, continued on the next page' if pg in halves else 'right half'})**")
                for x in b["blocks"]:
                    if half and x["type"] == "table_caption": continue
                    t = render(x["lines"], mk(over(pg)))
                    if x["type"] == "table_body":
                        for l in x["lines"]:
                            for s in l["spans"]: put(table(s.get("html", "")))
                        if any(poor(s.get("html", "")) for l in x["lines"] for s in l["spans"]): picture(x, "Table, as printed")
                    elif x["type"].endswith("_caption") and CAP.match(t): put(f"**{unwrap(t) if page['raw'] else t}**")
                    elif x["type"] in ("image_body", "chart_body"): picture(x, label)
                    else: put(t)
                continue
            t = render(b["lines"], mk(over(pg)))
            if k == "title":
                num = re.match(cfg["head"], t)
                hkey = f"{int(num[1])}{cfg['sep']}{num[2].lstrip('0')} " if num else None
                hit = next((s for s in todo if (hkey and s.startswith(hkey)) or norm(s) == norm(t)
                            or not hkey and level[s] > cfg["depth"] and close(re.sub(r"^[\d.]+ ", "", s), t)), None)
                if hit:
                    todo.remove(hit)
                    if level[hit] > cfg["depth"]: put("### " + hit)
                    else: new(hit, pg); fresh = True
                    continue
                if pg == 1: continue                            # title page set in decorative type
                if pg - 1 in halves and re.fullmatch(r"\d\.\d+", t): continue      # number of a table on two pages
                if re.search(r"[\u4e00-\u9fff]|\d+ / Sheet Metal", t): continue    # MinerU artefact, running header
                if start and norm(t) in norm(chap) or re.fullmatch(r"(CHAPTER|APPENDIX)?\s*\w{0,6}", t): continue
                if problems and "APPENDIX" in t: continue       # running header
                put("### " + t)
            elif pg in halves and t == "TABLE": continue
            else: put(t)
        for b in page["discarded_blocks"]:
            if b["type"] == "page_footnote": put("> Footnote: " + render(b["lines"]))
        if fresh and cfg.get("plates"): sec["out"].append(mk(pg)); sec["p1"] = pg     # nothing of its own: its table went to the page before
        missed += [(pg, s) for s in todo]

    if "chapters" in cfg:                     # "TABLE 3.7" and its title come as two captions
        for s in secs:
            o = s["out"] = [y for x in s["out"] for y in ([x] if not re.search(r"\n\nTABLE [\d.]+\*\*$", x) else x.replace("\n\n", "**\n\n**").split("\n\n"))]
            for i in range(len(o) - 1, 0, -1):
                if re.fullmatch(r"(\*\*|### |)TABLE [\d.]+(\*\*)?", o[i - 1]) and not re.match(r"<|!|#|\*", o[i]):
                    o[i - 1] = f"**{o[i - 1].strip('*# ')} {o.pop(i)}**"
    if OUT.exists(): shutil.rmtree(OUT)
    count, n = Counter(), 0
    for s in secs:
        if not any(not o.startswith("<!--") for o in s["out"]): continue
        m = re.match(r"(\d+)\. (.*)", s["chap"])
        a = re.match(r"([AB])\. (.*)", s["chap"])
        if m: num, name, head = f"{int(m[1]):02}", m[2], f"Chapter {m[1]}: {m[2]}"
        elif a: num, name, head = f"9{'AB'.index(a[1])}-appendix-{a[1]}", a[2], f"Appendix {a[1]}: {a[2]}"
        else: num, name, head = cfg.get("front", {}).get(s["chap"], "00" if "Symbols" in s["chap"] else "92"), s["chap"], s["chap"]
        part = [t for c, t in cfg["parts"] if m and int(m[1]) >= c][-1:] or [""]
        d = OUT / slug(f"{num}-{name}"); d.mkdir(parents=True, exist_ok=True)
        fn = d / f"{count[d]:02}-{slug(re.sub(r' \[[\d, ]+\]$', '', s['title']))}.md"; count[d] += 1; n += 1
        a0, a1 = prn[s["p0"] - 1], prn[s["p1"] - 1]
        fn.write_text(f"---\ntitle: \"{s['title']}\"\nchapter: \"{head}\"\npart: \"{part[0]}\"\n"
                      f"pages: \"{a0}-{a1}\"\npdf_pages: \"{s['p0']}-{s['p1']}\"\n---\n\n"
                      f"# {s['title']} ({head})\n\n" + "\n\n".join(s["out"]) + "\n")
    print(f"{key}: {n} files, {len(count)} chapters, pdf pages {min(chapters)}-{stop - 1}, {nimg} image links")
    for m in lostimg: print("image not in parts/images/:", *m)
    for m in missed: print("bookmark with no matching heading:", *m)
    return pages, prn, secs


if __name__ == "__main__":
    for k in sys.argv[1:] or BOOKS: main(k)
