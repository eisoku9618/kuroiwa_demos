# Publish a LaTeX article

Give the publisher a main TeX file and a new or empty output directory. It
builds the PDF with XeLaTeX and uses Pandoc and KaTeX for the HTML edition.
A browser checks local images, formulas and layout at 390 and 320 pixels.
No API key is required. Keep the generated files outside Git.

## Build locally

Run these commands from the repository root. Use Python 3.12, Node.js, Chrome
or Chromium, XeLaTeX, pbibtex, Pandoc, Poppler and Ghostscript. The
[shared workflow](../../.github/workflows/publish-article.yml) lists the
Ubuntu packages, including Japanese fonts and TikZ support.

    python3 -m pip install lxml==6.0.2 playwright==1.56.0
    work=$(mktemp -d)
    npm install --prefix "$work" --ignore-scripts katex@0.16.33
    export NODE_PATH="$work/node_modules"
    python3 tools/publishing/publish.py tex/example/example.tex "$work/example"
    python3 -m unittest discover -s tools/publishing

Open the generated file at $work/example/index.html. The PDF has the same
base name as the entry point. Keep the HTML, CSS, fonts, images and PDF
together. Use a different output directory for each article.

## Prepare a source

- Start with a standard LaTeX document. Use title and author metadata and
  ordinary section commands. The language tag defaults to Japanese. Pass
  --lang en for an English article.
- Put literal input or include commands on separate lines. Resolve paths from
  the main document directory. Body inputs and images must stay under it.
- Use equation labels and eqref for links to the PDF equation numbers. The
  publisher renders TikZ drawings as SVGs. It also bundles local PNG, JPEG,
  SVG, PDF and EPS images.
- For custom layout commands, put Pandoc macro definitions in an optional
  file beside the main document. For example, paper.tex can use
  paper.pandoc.tex. Map custom headings to section commands and notes to
  quotes. The PDF build ignores these definitions. Use --number-level 3 to
  number the resulting HTML h3 headings.
- Pandoc supports a subset of LaTeX. Check custom macros, complex tables,
  equation numbering and image captions in the generated edition.

## Use GitHub Actions

Call the shared workflow from an article workflow. Set its path filters to
cover the source, its dependencies, the publishing tools and both workflows.
A minimal job for the example is shown below.

    jobs:
      build:
        uses: ./.github/workflows/publish-article.yml
        with:
          source: tex/example/example.tex
          artifact: typesetting-example

The default job uploads an artifact. To stage the output for GitHub Pages,
set pages to true and provide a separate deployment job in the caller.
Only the default branch can stage a Pages artifact. A deployment replaces
the repository site, so combine multiple articles into one site before
deploying them together.

For articles with generated figures, upload the vector PDFs from a preceding
job and pass the artifact name as `figures_artifact` and the figure directory
as `figures_dir` to the shared workflow. The HTML edition converts those PDFs
to SVG. Keep article-specific numerical checks in the caller. The
[writing workflow](../../.github/workflows/technical-writing.yml) runs the
[shared editorial checks](../../CONTRIBUTING.md) independently.
