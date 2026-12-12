# Contributing technical articles

Before drafting or reviewing Markdown or LaTeX, read the
[technical writing guide](docs/technical-writing.md). Use its questions to
outline the article and review the draft in reading order. If you use a
writing assistant, give it that same guide and the article sources.

Run the same checks as GitHub Actions from the repository root with Python 3.

    python3 tools/review_writing.py
    python3 -m unittest discover -s tools

To review one article, pass its Markdown file or LaTeX entry point.

    python3 tools/review_writing.py tex/example/example.tex

The checker follows literal LaTeX inputs in reading order. It checks for
equation-first sections, potentially unexplained subscripts, and consecutive
equation blocks without a transition. The questions in the guide are also the
messages in the report. Warnings are advisory. Review them in context and use
the full guide to check the reasoning, assumptions, and organization yourself.
The shared workflow runs offline without a model or API key.

When editing the guide, keep the three level-three headings and the question
under each one in sync with the checker. Tests catch missing questions.
