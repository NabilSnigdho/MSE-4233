# MSE-4233: Metal Working

Course notes for MSE-4233, published as a [Quarto](https://quarto.org) website, plus a script that makes the course textbook searchable locally.

## Layout

| Path | Contents |
|---|---|
| `index.qmd`, `notes/` | Website pages |
| `_quarto.yml`, `styles.css` | Website configuration and styling |
| `textbooks/<book>/pdf2md.py` | Converts the book's `main.pdf` to Markdown |
| `textbooks/<book>/md/` | Generated Markdown, one file per section (not in git) |

The book's PDF (`main.pdf`), its extracted text (`md/`) and the search index (`.qmd/`) stay out of git: the book is copyrighted and this repo is public.

## Website

```bash
quarto preview    # local preview with live reload
quarto render     # build into _site/
```

Add notes as `.qmd` files under `notes/`. Every push to `main` publishes the site to the `gh-pages` branch through GitHub Actions.

## Textbook search

The textbook is Kalpakjian & Schmid, *Manufacturing Engineering and Technology*, 8th edition in SI units. Search uses [qmd](https://github.com/tobi/qmd), which runs locally.

Set up once, from the project root. You need your own copy of the book, saved as `main.pdf` beside `pdf2md.py`, and PyMuPDF (`python-pymupdf` on Arch):

```bash
python3 textbooks/manufacturing-engineering-and-technology-8e-si/pdf2md.py   # writes md/
bun install -g @tobilu/qmd
qmd init
qmd collection add textbooks/manufacturing-engineering-and-technology-8e-si/md --name kalpakjian
qmd embed         # only needed for vsearch and query; downloads a model
```

Then search:

```bash
qmd search "roll force" -c kalpakjian                              # exact terms, instant
qmd vsearch "why is the sheet thicker in the middle" -c kalpakjian # by meaning
qmd query "what causes earing in deep drawing" -c kalpakjian       # both, reranked; slowest
```

Page markers such as `<!-- p. 368 (pdf 369) -->` give the printed page and the PDF page. Equations are plain text and figures are captions and labels only, so check the PDF before relying on either.

### Regenerating the Markdown

After changing the script:

```bash
python3 textbooks/manufacturing-engineering-and-technology-8e-si/pdf2md.py
qmd update && qmd embed
```

The script is tuned to this PDF's fonts and layout and will not work on other books unchanged.
