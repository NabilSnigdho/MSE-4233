#!/usr/bin/env python3
"""Turn MinerU's JSON for a scanned textbook into one Markdown file per section.

Usage: python3 textbooks/mineru2md.py [dieter|altan ...]     # default: both
Reads <book>/parts/MinerU_part-*.json, writes <book>/md/. Section boundaries come from the
PDF's bookmarks; text, LaTeX and tables from MinerU.
"""
import json, re, shutil, sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
import pymupdf

HERE = Path(__file__).resolve().parent
VOCAB = Counter()
CAP = re.compile(r"^\W*(Figure|Fig\.|Table)\s*[A-Z\d]", re.I)
# lost: captions MinerU swallowed into the picture; keyed by PDF page, all at the top of the page.
# head: a numbered section heading. pages: printed numbers the page headers do not give.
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


def table(html):
    return re.sub(r"<eq>(.*?)</eq>", lambda m: f"${tidy(m[1])}$", html, flags=re.S)


def slug(s): return re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-.")[:70]
def close(a, b): return SequenceMatcher(None, norm(a), norm(b)).ratio() > .85
def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())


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
    prn = printed_pages(pages, cfg.get("pages", {}))
    chapters, sections, level = {}, {}, {}
    toc = doc.get_toc()
    stop = cfg["stop"] if isinstance(cfg["stop"], int) else next(p for _, t, p in toc if t == cfg["stop"])
    for lv, t, p in toc:
        t = t.strip()
        if p >= stop or not re.search(r"[A-Za-z]{3}", t): continue
        if lv == 1 and t not in ("Preface", "Table of Contents"): chapters[p] = t
        elif lv > 1: sections.setdefault(p, []).append(t); level[t] = lv

    secs, sec, chap, missed = [], None, None, []
    def mk(pg): return f"<!-- p. {prn[pg - 1] or '?'} (pdf {pg}) -->"
    def new(title, pg):
        nonlocal sec
        sec = dict(chap=chap, title=title, p0=pg, p1=pg, out=[]); secs.append(sec)

    nprob = 0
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
        if pg in cfg["lost"]: put(f"**{cfg["lost"][pg]}**")
        for b in blocks:
            k = b["type"]
            if k == "table" and any(x.get("lines_deleted") for x in b["blocks"]): sec["p1"] = pg    # merged into the page before
            if k in ("image", "chart", "table", "code"):
                for x in b["blocks"]:
                    t = render(x["lines"], mk(pg + 1))
                    if x["type"] == "table_body":
                        for l in x["lines"]:
                            for s in l["spans"]: put(table(s.get("html", "")))
                    elif x["type"].endswith("_caption") and CAP.match(t): put(f"**{unwrap(t) if page['raw'] else t}**")
                    elif x["type"] in ("image_body", "chart_body"): pass
                    else: put(t)
                continue
            t = render(b["lines"], mk(pg + 1))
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
                if re.search(r"[\u4e00-\u9fff]|\d+ / Sheet Metal", t): continue    # MinerU artefact, running header
                if start and norm(t) in norm(chap) or re.fullmatch(r"(CHAPTER|APPENDIX)?\s*\w{0,6}", t): continue
                if problems and "APPENDIX" in t: continue       # running header
                put("### " + t)
            else: put(t)
        for b in page["discarded_blocks"]:
            if b["type"] == "page_footnote": put("> Footnote: " + render(b["lines"]))
        missed += [(pg, s) for s in todo]

    if OUT.exists(): shutil.rmtree(OUT)
    count, n = Counter(), 0
    for s in secs:
        if not any(not o.startswith("<!--") for o in s["out"]): continue
        m = re.match(r"(\d+)\. (.*)", s["chap"])
        a = re.match(r"([AB])\. (.*)", s["chap"])
        if m: num, name, head = f"{int(m[1]):02}", m[2], f"Chapter {m[1]}: {m[2]}"
        elif a: num, name, head = f"9{'AB'.index(a[1])}-appendix-{a[1]}", a[2], f"Appendix {a[1]}: {a[2]}"
        else: num, name, head = "00" if "Symbols" in s["chap"] else "92", s["chap"], s["chap"]
        part = [t for c, t in cfg["parts"] if m and int(m[1]) >= c][-1:] or [""]
        d = OUT / slug(f"{num}-{name}"); d.mkdir(parents=True, exist_ok=True)
        fn = d / f"{count[d]:02}-{slug(s['title'])}.md"; count[d] += 1; n += 1
        a0, a1 = prn[s["p0"] - 1], prn[s["p1"] - 1]
        fn.write_text(f"---\ntitle: \"{s['title']}\"\nchapter: \"{head}\"\npart: \"{part[0]}\"\n"
                      f"pages: \"{a0}-{a1}\"\npdf_pages: \"{s['p0']}-{s['p1']}\"\n---\n\n"
                      f"# {s['title']} ({head})\n\n" + "\n\n".join(s["out"]) + "\n")
    print(f"{key}: {n} files, {len(count)} chapters, pdf pages {min(chapters)}-{stop - 1}")
    for m in missed: print("bookmark with no matching heading:", *m)
    return pages, prn, secs


if __name__ == "__main__":
    for k in sys.argv[1:] or BOOKS: main(k)
