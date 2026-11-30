# Architecture (current implementation)

The initial implementation keeps the analyzer in one Python module and preserves its original pipeline.

1. **Repository discovery** — validates the target Git working tree and obtains tracked `.py` files using Git.
2. **Static analysis** — Tree-sitter parses each Python file and the analyzer calculates function and module metrics.
3. **Git analysis** — per-file history is inspected for commits, insertions, deletions, churn, contributors, and commit-subject categories.
4. **Rule engine** — AST, Git, and combined rules create structured findings.
5. **Reporting** — results are aggregated and serialized as JSON.

The CLI entry point accepts the target repository and report output path. The analysis functions and rule-engine architecture have otherwise been retained.
