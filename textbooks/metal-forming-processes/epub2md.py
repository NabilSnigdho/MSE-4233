#!/usr/bin/env python3
"""Turn main.epub (Huda, Metal Forming Processes, Springer 2024) into one Markdown file per section.

Usage: python3 epub2md.py           # writes ./md/ next to this script
Equations keep the publisher's LaTeX; page markers are the printed pages.
"""
import re, shutil, zipfile
from pathlib import Path
from lxml import etree

HERE = Path(__file__).resolve().parent
OUT = HERE / "md"
X = "{http://www.w3.org/1999/xhtml}"
EPUB = "{http://www.idpf.org/2007/ops}type"
PARTS = [(1, ""), (2, "Part I: Theory of Metal Forming"), (5, "Part II: Bulk-Metal Forming Processes"),
         (9, "Part III: Sheet Metal Forming"), (13, "Part IV: Worked Projects on Metal Forming and Business")]
BLOCK = {"p", "div", "section", "li", "dd", "dt", "figure", "figcaption", "ol", "ul", "dl", "aside", "header", "h4", "h5", "h6"}


def slug(s): return re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-.")[:70]


def tex(s):
    s = s.strip().strip("$").strip()
    s = re.sub(r"\\kern-?[\d.]+em\s?|\{\\displaystyle\s", lambda m: "{" if "display" in m[0] else " ", s)
    s = re.sub(r"\\(?:mathrm|mathit)\{(\w)\}", r"\1", s).replace(r"\hbox{--}", "-").replace(r"\hbox{-}", "-").replace("{}", "")
    return re.sub(r"\s+", " ", s).strip()


class Book:
    def __init__(b): b.page, b.secs, b.chap = "?", [], None
    def new(b, title): b.secs.append(dict(chap=b.chap, title=title, p0=b.page, p1=b.page, out=[], buf="", moved=True))
    def text(b, t):
        if not b.secs or not t: return
        s = b.secs[-1]
        if s["moved"] and t.strip():
            s["buf"] += f"<!-- p. {b.page} --> "; s["moved"] = False; s["p1"] = b.page
            if len(s["out"]) == 0 and s["buf"].startswith("<!--"): s["p0"] = b.page
        s["buf"] += t
    def flush(b, pre=""):
        if not b.secs: return
        s = b.secs[-1]; t = re.sub(r"\s+", " ", s["buf"]).strip(); s["buf"] = ""
        if t: s["out"].append(pre + t)

    def walk(b, e, li=""):
        if not isinstance(e.tag, str): return
        k, cls = e.tag.replace(X, ""), e.get("class", "")
        if "pagebreak" in (e.get(EPUB) or ""):
            b.page = e.get("title") or e.get("aria-label")
            if b.secs: b.secs[-1]["moved"] = True
            return
        if k in ("script", "style", "head") or re.search(r"ChapterContextInformation|AuthorGroup|Affiliation|ContextInformation", cls): return
        flat = lambda: re.sub(r"\s+", " ", "".join(e.itertext())).strip()
        def pages():
            for x in e.iter():
                if isinstance(x.tag, str) and "pagebreak" in (x.get(EPUB) or ""): b.page = x.get("title")
        if k == "h1": pages(); b.flush(); return
        if k == "h2": pages(); b.flush(); b.new(flat()); return
        if k == "h3" or k in ("h4", "h5"):
            b.flush(); pages(); b.text(""); b.secs and b.secs[-1]["out"].append("### " + flat()); return
        if k == "img":
            alt = e.get("alt") or ""
            if "$" in alt: b.text(f"${tex(alt)}$")
            return
        if k == "div" and re.search(r"\bEquation\b", cls):
            b.flush(); num = [x for x in e.iter(X + "div") if "EquationNumber" in x.get("class", "")]
            n = "".join(num[0].itertext()).strip().strip("()") if num else ""
            for im in e.iter(X + "img"):
                if "$" in (im.get("alt") or ""):
                    b.text(f"$${tex(im.get('alt'))}" + (f"\\tag{{{n}}}" if n else "") + "$$"); n = ""
            b.flush(); return
        if "TextObject" in cls: b.flush(); b.text("Figure description: " + flat()); b.flush(); return
        if k == "table":
            b.flush()
            for tr in e.iter(X + "tr"):
                cells = []
                for c in tr:
                    if isinstance(c.tag, str): keep = b.secs[-1]["buf"]; b.secs[-1]["buf"] = ""; b.kids(c); cells.append(re.sub(r"\s+", " ", b.secs[-1]["buf"]).strip()); b.secs[-1]["buf"] = keep
                b.text(" | ".join(cells)); b.flush("> ")
            return
        if k in ("sub", "sup"):
            t = flat(); 
            if t: b.text(("_" if k == "sub" else "^") + (t if len(t) == 1 else "{" + t + "}"))
            return
        if "CaptionNumber" in cls: b.text(f"**{flat()}** "); return
        if k == "br": b.text(" "); return
        block = k in BLOCK and not re.search("ItemNumber|ItemContent|SimplePara", cls)
        if block: b.flush(li)
        if k == "li": b.text("- ")
        b.kids(e)
        if block: b.flush()
        elif re.search("ItemNumber|SimplePara", cls): b.text(" ")

    def kids(b, e):
        b.text(e.text or "")
        for c in e:
            if isinstance(c.tag, str): b.walk(c)
            b.text(c.tail or "")


def main():
    b = Book(); z = zipfile.ZipFile(HERE / "main.epub")
    names = {int(m[1]): n for n in z.namelist() if (m := re.search(r"_En_(\d+)_Chapter\.xhtml$", n))}
    for num in sorted(names):
        root = etree.fromstring(z.read(names[num]), etree.XMLParser(resolve_entities=False, no_network=True))
        h1 = next(root.iter(X + "h1")); t = re.sub(r"^\d+\.\s*", "", re.sub(r"\s+", " ", "".join(h1.itertext())).strip())
        b.chap = (num, t); b.new("Overview"); b.kids(root.find(X + "body")); b.flush()
    if OUT.exists(): shutil.rmtree(OUT)
    n, count = 0, {}
    for s in b.secs:
        if not s["out"]: continue
        num, name = s["chap"]; head = f"Chapter {num}: {name}"
        d = OUT / slug(f"{num:02}-{name}"); d.mkdir(parents=True, exist_ok=True)
        i = count[num] = count.get(num, -1) + 1; n += 1
        part = [p for c, p in PARTS if c <= num][-1]
        (d / f"{i:02}-{slug(s['title'])}.md").write_text(
            f"---\ntitle: \"{s['title']}\"\nchapter: \"{head}\"\npart: \"{part}\"\npages: \"{s['p0']}-{s['p1']}\"\n---\n\n"
            f"# {s['title']} ({head})\n\n" + "\n\n".join(s["out"]) + "\n")
    print(f"{n} files, {len(count)} chapters")


if __name__ == "__main__": main()
