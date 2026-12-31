# MSE-4233: Metal Working

Course notes for MSE-4233, published as a [Quarto](https://quarto.org) website, plus scripts that make the course textbooks searchable locally.

## Layout

| Path | Contents |
|---|---|
| `index.qmd`, `notes/` | Website pages |
| `_quarto.yml`, `styles.css` | Website configuration and styling |
| `textbooks/<book>/pdf2md.py` | Converts the book's `main.pdf` to Markdown |
| `textbooks/mineru2md.py` | Converts MinerU's JSON for Dieter, Altan and Wusatowski to Markdown |
| `textbooks/metal-forming-processes/epub2md.py` | Converts Huda's `main.epub` to Markdown |
| `textbooks/textbook2md.py` | Converts Bhaduri, Meyers, Schuler, Gupta and Wright (`main.pdf` in each folder) |
| `textbooks/<book>/parts/` | MinerU's JSON and `images/` for those three books (not in git) |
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

### Second book: Dieter, *Mechanical Metallurgy*

The PDF is a scan, so its text comes from [MinerU](https://github.com/opendatalab/MinerU). Save the PDF as `mechanical-metallurgy.pdf` in `textbooks/mechanical-metallurgy/`, and MinerU's JSON for consecutive page ranges as `parts/MinerU_part-001*.json`, `parts/MinerU_part-002*.json` and so on. Then:

```bash
python3 textbooks/mineru2md.py dieter
qmd collection add textbooks/mechanical-metallurgy/md --name dieter
qmd embed
```

Search it with `-c dieter`. Equations are LaTeX.

Figures link to image files in `parts/images/`. Save there every image the JSON links to, named by the last part of its `cdn-mineru` URL. No script downloads them and the links may expire, so do not delete the folder. The converter lists any image it cannot find.

### Other books

| Collection | Book | Folder under `textbooks/` |
|---|---|---|
| `bhaduri` | Bhaduri, *Mechanical Properties and Working of Metals and Alloys* | `mechanical-properties-and-working-of-metals-and-alloys` |
| `meyers` | Meyers & Chawla, *Mechanical Behavior of Materials*, 2nd ed. | `mechanical-behavior-of-materials` |
| `schuler` | Schuler, *Metal Forming Handbook* | `metal-forming-handbook` |
| `altan` | Altan & Tekkaya, *Sheet Metal Forming: Fundamentals* | `sheet-metal-forming-fundamentals` |
| `huda` | Huda, *Metal Forming Processes* | `metal-forming-processes` |
| `gupta` | Gupta, *Steel Rolling: Principle, Process & Application* | `steel-rolling` |
| `wusatowski` | Wusatowski, *Fundamentals of Rolling* | `fundamentals-of-rolling` |
| `wright` | Wright, *Wire Technology: Process Engineering and Metallurgy* | `wire-technology` |
| `ferrous` | Dove (ed.), *Ferrous Wire*, Vol. 1 | `ferrous-wire` |

Save each book as `main.pdf` (`main.epub` for Huda) in its folder. The converters need PyMuPDF, pikepdf and lxml:

```bash
python3 textbooks/textbook2md.py                     # Bhaduri, Meyers, Schuler, Gupta, Wright; or name one
python3 textbooks/mineru2md.py altan wusatowski      # need MinerU JSON and images in parts/, like Dieter
python3 textbooks/metal-forming-processes/epub2md.py
python3 textbooks/ferrous-wire/pdf2md.py
qmd collection add textbooks/<folder>/md --name <collection>
qmd embed
```

### Regenerating the Markdown

After changing the script:

```bash
python3 textbooks/manufacturing-engineering-and-technology-8e-si/pdf2md.py
qmd update && qmd embed
```

The script is tuned to this PDF's fonts and layout and will not work on other books unchanged.
