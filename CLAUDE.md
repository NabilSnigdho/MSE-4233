# CLAUDE.md

Course notes for MSE-4233 (Metal Working): a Quarto website plus a searchable textbook. See `README.md` for setup and layout.

## Website

- Only `index.qmd` and `notes/**/*.qmd` are rendered (`_quarto.yml`). Put new notes in `notes/`.
- Check changes with `quarto render`.
- The GitHub repo is public, and every push to `main` deploys the site.

## Looking things up in the textbook

Kalpakjian & Schmid, 8th ed. SI, is indexed by qmd as collection `kalpakjian`. Search it instead of reading `main.pdf` (1313 pages). Run from the project root:

```bash
qmd search "roll force" -c kalpakjian       # exact terms, instant; try this first
qmd query $'intent: ...\nlex: ...\nvec: ...' -c kalpakjian   # by meaning, can take about 45 s
qmd get "qmd://kalpakjian/<path>.md:<line>:<count>"
```

- Read the section before answering; search snippets are only leads.
- Cite the printed page. Markers look like `<!-- p. 368 (pdf 369) -->`; PDF page = printed page + 1.
- Equations are flattened to text (`_` subscript, `^` superscript) and some unnumbered ones are garbled. Figures are captions and labels only. Check the PDF page before using an equation or describing a figure: `pdftoppm -r 100 -f <pdf page> -l <pdf page> -png main.pdf <out>`.
- Other editions have different page numbers.
- The book misprints Chapter 35's title as a copy of Chapter 34's. `pdf2md.py` renames it "Engineering Metrology and Instrumentation".

## Generated files

Never edit `textbooks/*/md/` by hand: `pdf2md.py` deletes and rebuilds it (about 30 s). Fix the script, rerun it, then run `qmd update && qmd embed`.

## Local-only material

`latest/`, `questions/`, `Metal Working Mazed Sir/` and `Metal Working_PPM sir/` are source material excluded through `.git/info/exclude`. Do not commit them.

`main.pdf`, `textbooks/*/md/` and `.qmd/` are gitignored. The book is copyrighted and the repo is public, so never commit its text, including long excerpts in notes.
