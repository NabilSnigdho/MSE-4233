#!/usr/bin/env python3
"""Convert Dove (ed.), Ferrous Wire Vol. 1 (1989) to Markdown, one file per section, for qmd.

Usage: python3 textbooks/ferrous-wire/pdf2md.py      (reads main.pdf, rebuilds md/)

The PDF is a scan with an OCR text layer, so equations, symbols and tables are unreliable: check the page.
EQUATIONS holds the main wire drawing equations, typed from the page images.
Lettering inside figures is collected in "Figure text" lines; OCR noise is dropped.
"""
import re, shutil
from collections import Counter
from pathlib import Path
import pymupdf

HERE = Path(__file__).parent
OFFSET = 10                                              # PDF page = printed + 10 throughout
# number, title, first printed page (from the contents page; the OCR misses the numbers)
CHAPTERS = [tuple(x.split("|")) for x in """1|A Short History of the Wire Industry|1
2|Events Leading to Modern Steel Making|9
3|Modern Steel Manufacture|37
4|Continuous Casting|45
5|Production of Wire Rod|63
5A|Controlled Cooling of Wire Rod|87
5B|The Modern Morgan High Speed Mill|107
5C|Rod Defects|117
6|Chemical Cleaning and Coating|133
7|An Overview of Mechanical Descaling|209
7A|Continuous Conveyorized Loop Descaling|227
8|Deformation in Cold Drawing and its Effect|237
8A|The Theory of Wire Drawing|259
9|Wire Drawing Machinery|279
10|The Cooling of Wire During Drawing|321
11|Wire Drawing Dies|331
11A|Carbide Dies and Finishing Equipment|349
12|Lubrication of Ferrous Wire|363
13|Welding in the Wire Industry|377
14|Heat Treatment of Ferrous Wire|403
14A|Stress Relief|411
14B|Annealing|429
14C|Oil Tempering|447
14D|Patenting|467
14E|Fluidized Bed Heat Treatment|491
15|Corrosion of Steel and its Protective Coatings|499
16|Galvanizing and Other Coatings on Steel Wire|527
17|Straightening and Cutting Machines|569
18|Testing Ferrous Wire|583
19|The Elements of Statistical Quality Control|603
Appendix A|Conversion Factors|613
|skip: tables of numbers|615
Appendix G|Wiredrawing Drafting|655
|end|659""".split("\n")]
# equations the OCR garbles, typed in from the page images; added after the page's text
EQUATIONS = {
    260: ["T = P/(A_2 h d) × 1.069×10^-4 (temperature rise in °F; P die pull in lb, A_2 exit area in in², h = 0.115, d density in lb/in³)"],
    262: ["Equation A (Lewis): Die pull = (A − a) Y (1 + μ cot α) (A, a area before and after; Y mean yield point; α half the included die angle)",
          "Equation B: P = 43.56 d² S K (printed '43.56d² = x SK'; d diameter after drawing in inches, S tensile strength before the draft in psi, K from Table 8A-I)"],
    263: ["Equation C: P = A T F and HP = A T S F/33,000 (A area before minus area after; T tensile strength before the die; S speed in ft/min; F from Figs. 8A-1, 8A-2)",
          "Table 8A-I: HP = DP × (ft/min)/33,000 = 0.00132 d² M S K; DP = 43.56 d² S K"],
    267: ["Wistreich, small angle: P ≈ A_2 U · 2r(1 + μ cot α)/(2 − r), for α < 25r/(2 − r)",
          "Wistreich, large angle: P ≈ A_2 U · (1 + μ cot α)(1.73r + 0.035α)/(2 − r), for α > 25r/(2 − r) (the > sign is missing in print)",
          "U average tensile strength before and after drawing; r = 1 − A_2/A_1; α die semi-angle in degrees; μ mean coefficient of friction"],
    273: ["P = Q + F, and without back pull P_o = F_o (P drawing force, Q back pull, F die load)"],
}
SMALL = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "its", "of", "on", "or", "the", "to", "vs", "with", "during", "after", "before", "between", "due", "through", "under"}
CAP = re.compile(r"^(Fig(ure|s)?\b|Table\b|TABLE\b)")
words = lambda t: re.findall(r"[A-Za-z]{2,}", t)
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:70]


def read(page):
    """-> visual lines [x0, y0, x1, y1, text], fragments on one baseline joined; wide gaps become ' | '."""
    out = []
    raw = [(l["bbox"], "".join(s["text"] for s in l["spans"]).strip())
           for b in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"] for l in b.get("lines", [])]
    for (x0, y0, x1, y1), t in sorted((r for r in raw if r[1]), key=lambda r: (r[0][1] + r[0][3], r[0][0])):
        mid = (y0 + y1) / 2
        if out and abs(mid - out[-1][0]) < 3.5: out[-1][1].append((x0, y0, x1, y1, t))
        else: out.append([mid, [(x0, y0, x1, y1, t)]])
    lines = []
    for _, fr in out:
        fr.sort(); t = fr[0][4]
        for a, b in zip(fr, fr[1:]): t += (" | " if b[0] - a[2] > 14 else " ") + b[4]
        lines.append([fr[0][0], min(f[1] for f in fr), max(f[2] for f in fr), max(f[3] for f in fr), re.sub(r"\s+", " ", t)])
    return lines


def convert():
    doc = pymupdf.open(HERE / "main.pdf")
    pages = [read(p) for p in doc]
    vocab = Counter(w.lower() for p in pages for l in p for w in words(l[4]))
    known = lambda w: vocab[w.lower()] >= 4

    def quality(t):
        """share of characters in known words or plain numbers"""
        tok = [re.sub(r"^\W+|\W+$", "", x) for x in t.split()]
        n = sum(len(x) for x in tok) or 1
        return sum(len(x) for x in tok if re.fullmatch(r"[\d.,/%°-]+", x) or all(known(w) for w in words(x)) and len(re.findall("[a-z]", x.lower())) > 1) / n

    def plain(t):
        """a line of sentence text, even with names or rare words in it"""
        return len(words(t)) > 4 and sum(map(known, words(t))) > .5 * len(words(t)) and len(re.findall(r"[A-Za-z0-9 ,.;:()°“”’-]", t)) > .93 * len(t) and "|" not in t

    def title(t):
        w = t.split()
        return (2 < len(t) < 60 and len(w) <= 9 and t[0].isupper() and not re.search(r"[.,;:=|]$|[=|~_\\<>{}\[\]]|\d{3}", t) and quality(t) > .85
                and len(max(words(t) or [""], key=len)) > 3 and all(x[0].isupper() or x.lower() in SMALL or not x[0].isalpha() for x in w))

    def glue(a, b):
        if a.endswith("-") and re.match(r"[a-z]", b):
            h, t = re.search(r"([A-Za-z]*)-$", a)[1], re.match(r"[a-z]+", b)[0]
            return a[:-1] + b if vocab[(h + t).lower()] or not (known(h) and known(t)) else a + b
        return a + " " + b

    md = HERE / "md"
    shutil.rmtree(md, ignore_errors=True)
    files = 0
    for k, (num, name, first) in enumerate(CHAPTERS[:-1]):
        if not num: continue
        app = num.startswith("App")
        chap = f"{num}: {name}" if app else f"Chapter {num}: {name}"
        folder = md / slug(f"{'' if app or len(re.sub('[A-Z]', '', num)) > 1 else '0'}{num} {name}")
        folder.mkdir(parents=True)
        secs = [dict(title="Overview", out=[], p0=int(first), p1=int(first))]
        para, kind, fig = [], None, []

        def flush():
            nonlocal para, kind
            if para:
                t = para[0]
                for x in para[1:]: t = glue(t, x)
                secs[-1]["out"].append(t)
            para, kind = [], None

        for pg in range(int(first), int(CHAPTERS[k + 1][2])):
            lines = pages[pg + OFFSET - 1]
            opening = pg == int(first)
            if opening:                                  # drop the printed title
                while lines and lines[0][1] < 95 and (norm(re.sub(r"^\W*\d*[A-G]?\W* ", "", lines[0][4])) in norm(name) or len(norm(lines[0][4])) < 5 or lines[0][4].startswith("Appendix")): lines = lines[1:]
            else:
                lines = [l for l in lines if not (l[3] < 48 and (re.search(r"FERROUS WIRE|^\W*\d{1,3}\b|\b\d{1,3}\W*$", l[4]) or l[4].upper() == l[4]))]
            if not lines: continue
            mark = f"<!-- p. {pg} (pdf {pg + OFFSET}) -->"
            if para: para.append(mark)
            else: secs[-1]["out"].append(mark)
            secs[-1]["p1"] = pg
            wide = [l for l in lines if l[2] - l[0] > 250]
            left = sorted(l[0] for l in wide)[len(wide) // 4] if wide else min(l[0] for l in lines)
            right = max((l[2] for l in wide), default=360)
            prev, fig, table = None, [], False
            for i, (x0, y0, x1, y1, t) in enumerate(lines):
                gap = y0 - prev if prev is not None else 99
                nxt = lines[i + 1] if i + 1 < len(lines) else None
                q, full = quality(t), x1 - x0 > .8 * (right - left)
                if CAP.match(t):
                    flush(); kind = "table" if t[0].upper() == "T" else "cap"; para = [t]; prev = y1
                    if kind == "table": flush(); table = True
                    continue
                if kind == "cap" and gap < 5 and q > .5: para.append(t); prev = y1; continue
                if kind == "cap": flush()
                prose = full and plain(t) or q > .7 and (full or x0 < left + 30 and len(words(t)) > 2)
                if title(t) and x0 < left + 12 and gap > 4 and nxt and nxt[1] - y1 < 16 and quality(nxt[4]) > .7 and nxt[2] - nxt[0] > .7 * (right - left) and "|" not in nxt[4]:
                    flush(); table = False
                    secs.append(dict(title=t, out=[mark], p0=pg, p1=pg)); prev = y1; continue
                if table and not (full and "|" not in t and q > .8 and len(words(t)) > 6):
                    if q > .4: secs[-1]["out"].append(t)
                    prev = y1; continue
                table = False
                cont = para and kind == "text" and (gap < 6 or prev is None)
                if not prose and not (cont and (q > .5 or plain(t)) and x0 < left + 30):
                    good = [w for w in re.split(r" \| ", t) if quality(w) > .85 and words(w) and len(max(words(w), key=len)) > 3]
                    if re.search(r"\w\s*=\s*\S", t) and q > .15 and len(t) < 90: flush(); secs[-1]["out"].append("> " + t + " (OCR; check the page)")
                    else: fig += good
                    prev = y1; continue
                item = re.match(r"^(\(?\d{1,2}[.)]|[•*]|\([a-z]\)) ", t)
                if para and prev is not None and (gap > 6 or 9 < x0 - left < 40 and full or item): flush()
                para.append(t); kind = "text"; prev = y1
            if kind == "cap": flush()
            if fig:
                s = "Figure text: " + "; ".join(dict.fromkeys(fig))
                if para: secs[-1].setdefault("late", []).append(s)
                else: secs[-1]["out"].append(s)
            if pg in EQUATIONS:
                sec = next((s for s in reversed(secs) if s["title"] == "The Mechanics of Wiredrawing"), secs[-1]) if pg == 267 else secs[-1]   # p. 267 also starts the next section
                sec.setdefault("late", []).append(f"Equations on p. {pg}, typed from the scan:\n\n" + "\n\n".join("> " + e for e in EQUATIONS[pg]))
            if not para and secs[-1].get("late"): secs[-1]["out"] += secs[-1].pop("late")
        flush()
        for n, s in enumerate(x for x in secs if any(not o.startswith("<!--") for o in x["out"])):
            head = f'---\ntitle: "{s["title"]}"\nchapter: "{chap}"\npages: "{s["p0"]}-{s["p1"]}"\npdf_pages: "{s["p0"] + OFFSET}-{s["p1"] + OFFSET}"\n---\n\n# {s["title"]} ({chap})\n\n'
            (folder / f"{n:02d}-{slug(s['title'])}.md").write_text(head + "\n\n".join(s["out"] + s.get("late", [])) + "\n")
            files += 1
    print(f"{files} files, {len(CHAPTERS) - 2} chapters and appendices")


if __name__ == "__main__": convert()
