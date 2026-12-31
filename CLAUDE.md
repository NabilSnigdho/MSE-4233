# CLAUDE.md

Course notes for MSE-4233 (Metal Working): a Quarto website plus eleven searchable textbooks. See `README.md` for setup and layout.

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
- `gupta`: Gupta, *Steel Rolling: Principle, Process & Application* (2021, 527 pages). Roll pass design by product, rolls, mills, defects.
- `wusatowski`: Wusatowski, *Fundamentals of Rolling* (1969, 700 pages). Spread, forward slip, roll force and torque methods, roll pass design, with worked examples. Old units (kg/mm²).
- `wright`: Wright, *Wire Technology: Process Engineering and Metallurgy* (2011, 337 pages). Wire drawing: die angle and Δ, drawing stress, friction, temperature, dies, pass schedules, breaks, copper and steel wire.
- `ferrous`: Dove (ed.), *Ferrous Wire*, Vol. 1 (Wire Association International, 1989, 696 pages). Steel wire practice: drawing theory (Ch. 8A), machines, dies, cooling, lubrication, descaling, patenting, annealing, coatings. An earlier book than the *Ferrous Wire Handbook* (2008) that "Theory of Wiredrawing" in `archive/` comes from; do not cite one for the other.

Leave out `-c` to search all of them.

Run from the project root:

```bash
qmd search "roll force" -c kalpakjian       # exact terms, instant; try this first
qmd query $'intent: ...\nlex: ...\nvec: ...' -c kalpakjian   # by meaning, can take about 45 s
qmd get "qmd://kalpakjian/<path>.md:<line>:<count>"
```

- Read the section before answering; search snippets are only leads.
- Cite the printed page. Markers look like `<!-- p. 368 (pdf 369) -->`. PDF page = printed + 1 in Kalpakjian, printed + 27 in Gupta, printed + 17 in Wright and printed + 10 in Ferrous Wire; in the others the offset differs or drifts, so use the marker. Wusatowski's offset grows from 5 to 21 because of unnumbered plates; their markers read `p. after 454`. `huda` is an EPUB: printed pages only.
- `dieter`, `altan`, `wusatowski`: equations are LaTeX from OCR (MinerU). Mostly accurate, but check the PDF page before relying on one.
- `huda`: equations are the publisher's LaTeX, reliable.
- `bhaduri`, `meyers`, `schuler`: equations are plain text rebuilt from the PDF (`(a)/(b)`, `√(...)`, `_sub`, `^sup`). Exponents or brackets are sometimes misplaced; check the PDF page.
- `gupta`: same plain-text equations, with a large bracket occasionally missing (e.g. p. 11). Ruled tables are Markdown tables, but merged cells leave blanks. Most figure lettering is part of the image, so it is not in the text.
- `wright`: same plain-text equations; the drawing-stress ones (Ch. 5) match the PDF. Tables are lines of cells split by ` | `; superscripts in small type (e.g. `10^th`) may land on a line of their own.
- `ferrous`: OCR of a scan. Prose is good; symbols, superscripts, reference numbers and table digits are often wrong. Only equations under "typed from the scan" (Ch. 8A) are checked; others are marked "OCR; check the page".
- Kalpakjian: equations are flattened to text (`_` subscript, `^` superscript) and some unnumbered ones are garbled.
- `dieter`, `altan`, `wusatowski`: figures link to a local image, e.g. `![Fig. 5.15](../../parts/images/<file>.jpg)`, relative to the file in `md/<chapter>/`. Open that image before describing a figure. `(part)` marks one panel of a figure. Tables whose text loses content also link to an image ("Table, as printed").
- Other books: figures are captions only (plus labels in Kalpakjian).
- Check the PDF page before using an equation, or a figure without an image: `pdftoppm -r 100 -f <pdf page> -l <pdf page> -png <book>.pdf <out>` (use `-r 40` for Dieter, whose pages are very large).
- Other editions have different page numbers.
- Kalpakjian misprints Chapter 35's title as a copy of Chapter 34's. `pdf2md.py` renames it "Engineering Metrology and Instrumentation".

## Generated files

Never edit `textbooks/*/md/` by hand: `pdf2md.py` (Kalpakjian, about 30 s), `textbooks/mineru2md.py [dieter|altan|wusatowski]` (a few seconds each, reads `parts/*.json`), `epub2md.py` (Huda) and `textbooks/textbook2md.py [bhaduri|meyers|schuler|gupta|wright]` (about 10 s each) and `textbooks/ferrous-wire/pdf2md.py` (about 5 s) delete and rebuild it. Fix the script, rerun it, then run `qmd update && qmd embed`.

Never delete or edit `textbooks/*/parts/`: it holds the raw MinerU JSON, and `parts/images/` holds the pictures the Markdown links to. No script regenerates them, and the CDN links in the JSON may expire.

## Local-only material

`archive/` (lectures, notes and book chapters by topic; the source is in brackets in most filenames) and `questions/` (past papers by series) are source material excluded through `.git/info/exclude`. Do not commit them.

Textbook PDFs and EPUBs, `textbooks/*/parts/`, `textbooks/*/md/` and `.qmd/` are gitignored. The books are copyrighted and the repo is public, so never commit these files. Notes may use textbook passages and figures with a citation (book, printed page), but not whole sections. To use a textbook figure, copy its image from `parts/images/` into `notes/images/` and cite the book, printed page and figure number. Teacher material may be reused freely, with credit.


<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:1105d646 -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

**Architecture in one line:** issues live in a local Dolt DB; sync uses `refs/dolt/data` on your git remote; `.beads/issues.jsonl` is a passive export. See https://github.com/gastownhall/beads/blob/main/docs/core-concepts/sync-concepts.md for details and anti-patterns.

## Agent Context Profiles

The managed Beads block is task-tracking guidance, not permission to override repository, user, or orchestrator instructions.

- **Conservative (default)**: Use `bd` for task tracking. Do not run git commits, git pushes, or Dolt remote sync unless explicitly asked. At handoff, report changed files, validation, and suggested next commands.
- **Minimal**: Keep tool instruction files as pointers to `bd prime`; use the same conservative git policy unless active instructions say otherwise.
- **Team-maintainer**: Only when the repository explicitly opts in, agents may close beads, run quality gates, commit, and push as part of session close. A current "do not commit" or "do not push" instruction still wins.

## Session Completion

This protocol applies when ending a Beads implementation workflow. It is subordinate to explicit user, repository, and orchestrator instructions.

1. **File issues for remaining work** - Create beads for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **Handle git/sync by active profile**:
   ```bash
   # Conservative/minimal/default: report status and proposed commands; wait for approval.
   git status

   # Team-maintainer opt-in only, unless current instructions forbid it:
   git pull --rebase
   git push
   git status
   ```
5. **Hand off** - Summarize changes, validation, issue status, and any blocked sync/commit/push step

**Critical rules:**
- Explicit user or orchestrator instructions override this Beads block.
- Do not commit or push without clear authority from the active profile or the current user request.
- If a required sync or push is blocked, stop and report the exact command and error.
<!-- END BEADS INTEGRATION -->
