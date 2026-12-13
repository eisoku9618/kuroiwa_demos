# Repository instructions for coding agents

## GitHub metadata must be in English

Write all pull request titles, pull request descriptions (bodies), and commit messages (subject and body) in English, regardless of the language used in the conversation or the files being changed. This applies to new PRs and updates to existing PRs, including documentation-only changes.

Before creating or updating a PR or committing, explicitly check that its metadata is in English. After creating or updating a PR, read back the title and body to verify them. Do not copy Japanese task descriptions directly into GitHub metadata; translate them into English first.

Japanese technical articles, LaTeX documents, and other file contents are allowed. Do not translate those merely to satisfy the metadata rule.

The PR metadata CI check rejects Japanese/CJK characters in PR titles, descriptions, and commit messages. It is a safeguard, not a complete language detector; the English requirement still applies even when the check passes.

Do not rewrite existing commit history or force-push solely to fix metadata without explicit authorization.

## Technical writing and visual explanations

For technical articles, make the narrative follow the reader's questions. Introduce physical quantities and assumptions before using them in equations, and derive new matrix or statistical expressions from the simpler model already explained. Use block diagrams, flowcharts, plots, or comparison figures proactively when they clarify signal paths, mathematical relationships, transient behavior, or the overall structure. Integrate them into the main text where they help answer the current question; label and reference them, and avoid decorative or redundant figures. Keep the original mathematical derivations and distinguish analytical illustrations from measured results.
