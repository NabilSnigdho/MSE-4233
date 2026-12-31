# CLAUDE.md

Course notes for MSE-4233 (Metal Working): a Quarto website plus seven searchable textbooks. See `README.md` for setup and layout.

## Website

- Only `index.qmd` and `notes/**/*.qmd` are rendered (`_quarto.yml`). Put new notes in `notes/`.
- Check changes with `quarto render`.
- The GitHub repo is public, and every push to `main` deploys the site.

## Looking things up in the textbooks

Indexed by qmd; search them instead of reading the PDFs:

- `kalpakjian`: Kalpakjian & Schmid, 8th ed. SI (`main.pdf`, 1313 pages). Processes and practice.
- `dieter`: Dieter, *Mechanical Metallurgy*, SI Metric ed. (`mechanical-metallurgy.pdf`, 766 pages). Theory and derivations.
- `bhaduri`: Bhaduri, *Mechanical Properties and Working of Metals and Alloys* (758 pages). Forming theory with solved problems.
- `huda`: Huda, *Metal Forming Processes* (2024, EPUB). Short, with worked numerical examples.
- `meyers`: Meyers & Chawla, *Mechanical Behavior of Materials*, 2nd ed. (882 pages). Deformation and fracture.
- `schuler`: Schuler, *Metal Forming Handbook* (1998, 573 pages). Presses, dies, industrial practice.
- `altan`: Altan & Tekkaya, *Sheet Metal Forming: Fundamentals* (346 pages).

Leave out `-c` to search all of them.

Run from the project root:

```bash
qmd search "roll force" -c kalpakjian       # exact terms, instant; try this first
qmd query $'intent: ...\nlex: ...\nvec: ...' -c kalpakjian   # by meaning, can take about 45 s
qmd get "qmd://kalpakjian/<path>.md:<line>:<count>"
```

- Read the section before answering; search snippets are only leads.
- Cite the printed page. Markers look like `<!-- p. 368 (pdf 369) -->`. PDF page = printed + 1 in Kalpakjian; in the others the offset differs or drifts, so use the marker. `huda` is an EPUB: printed pages only.
- `dieter`, `altan`: equations are LaTeX from OCR (MinerU). Mostly accurate, but check the PDF page before relying on one.
- `huda`: equations are the publisher's LaTeX, reliable.
- `bhaduri`, `meyers`, `schuler`: equations are plain text rebuilt from the PDF (`(a)/(b)`, `√(...)`, `_sub`, `^sup`). Exponents or brackets are sometimes misplaced; check the PDF page.
- Kalpakjian: equations are flattened to text (`_` subscript, `^` superscript) and some unnumbered ones are garbled.
- Figures are captions only (plus labels in Kalpakjian). Check the PDF page before using an equation or describing a figure: `pdftoppm -r 100 -f <pdf page> -l <pdf page> -png <book>.pdf <out>` (use `-r 40` for Dieter, whose pages are very large).
- Other editions have different page numbers.
- Kalpakjian misprints Chapter 35's title as a copy of Chapter 34's. `pdf2md.py` renames it "Engineering Metrology and Instrumentation".

## Generated files

Never edit `textbooks/*/md/` by hand: `pdf2md.py` (Kalpakjian, about 30 s), `textbooks/mineru2md.py [dieter|altan]` (about 2 s each, reads `parts/*.json`), `epub2md.py` (Huda) and `textbooks/textbook2md.py [bhaduri|meyers|schuler]` (about 10 s each) delete and rebuild it. Fix the script, rerun it, then run `qmd update && qmd embed`.

## Local-only material

`latest/`, `questions/`, `Metal Working Mazed Sir/` and `Metal Working_PPM sir/` are source material excluded through `.git/info/exclude`. Do not commit them.

Textbook PDFs and EPUBs, `textbooks/*/parts/`, `textbooks/*/md/` and `.qmd/` are gitignored. The books are copyrighted and the repo is public, so never commit its text, including long excerpts in notes.
