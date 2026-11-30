# AI Technical Debt Analyzer

**Status: Work in Progress (experimental first version)**

A Python-based repository analysis tool that combines Tree-sitter-based structural metrics, Git history metrics, and a rule-based detection engine to surface potential technical-debt indicators.

The current implementation is a static-analysis and heuristic rule engine. It does **not** currently use a trained machine-learning model or an LLM. The project is being developed toward a broader AI-assisted technical-debt analysis research direction.

## Current capabilities

- Finds tracked Python files in a Git working tree.
- Parses Python source using Tree-sitter.
- Collects file-level and function-level structural metrics.
- Examines per-file Git history, churn, contributors, and commit subjects.
- Applies eight initial rules (AST001–AST004, GIT001–GIT002, COM001–COM002).
- Produces a JSON report with findings and severity summaries.

## Detection rules

| Rule | Current condition | Scope |
|---|---|---|
| AST001 | Function cyclomatic complexity > 10 | Function |
| AST002 | Function cognitive complexity > 15 | Function |
| AST003 | Function maximum nesting depth > 4 | Function |
| AST004 | Function LOC > 50 | Function |
| GIT001 | File commits in the last 90 days > 10 | File |
| GIT002 | File churn in the last 90 days > 500 lines | File |
| COM001 | Highest function cognitive complexity > 15 **and** file commits in the last 90 days > 10 | File/function |
| COM002 | Highest function cyclomatic complexity > 10 **and** file churn in the last 90 days > 500 lines | File/function |

Threshold comparisons are strict (`>`). Severity levels are assigned by the current implementation's rule-specific thresholds.

## Requirements

- Python 3.10 or newer (recommended; compatibility with other versions has not yet been fully tested)
- Git installed and available on `PATH`
- Python packages listed in `requirements.txt`

## Setup

```bash
git clone https://github.com/YOUR_USERNAME/ai-technical-debt-analyzer.git
cd ai-technical-debt-analyzer

python -m venv .venv
```

Activate the environment:

**Windows PowerShell**
```powershell
.venv\\Scripts\\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Usage

Pass the path to the Git repository you want to analyze:

```bash
python src/ai_technical_debt_analyzer.py "PATH_TO_TARGET_REPOSITORY"
```

Choose a report output path:

```bash
python src/ai_technical_debt_analyzer.py "PATH_TO_TARGET_REPOSITORY" --output reports/technical_debt_report.json
```

The analyzer uses `git ls-files`, so it analyzes **tracked Python files**. Commit-history metrics require the target directory to be a valid Git working tree with accessible history.

## Output

The JSON report includes:

- Repository path and analysis timestamp
- Number of Python files analyzed
- Per-file static-analysis metrics
- Per-file Git metrics
- Rule findings, observed values, thresholds, and severity
- Repository-level finding counts by severity

**Privacy note:** Git analysis currently records contributor names and email addresses in the JSON report. Review generated reports before publishing them, especially when analyzing repositories that contain private contributor information.

## Important limitations

- The custom cyclomatic and cognitive complexity calculations are first-version approximations, not complete Radon or SonarPython implementations.
- Commit-message classification is heuristic and depends on keywords in commit subjects.
- Git churn and commit counts are file-history indicators, not proof that a file is defective or difficult to maintain.
- Current rules use manually selected initial thresholds; they have not yet been calibrated against a labeled benchmark.
- The analyzer currently targets Python source files.
- Files that fail analysis are recorded with an `analysis_error` entry; results should be reviewed rather than treated as definitive.
- No comprehensive automated test suite or formal accuracy evaluation is included in this initial publication.

## Project structure

```text
ai-technical-debt-analyzer/
├── README.md
├── requirements.txt
├── .gitignore
├── src/
│   └── ai_technical_debt_analyzer.py
└── docs/
    ├── architecture.md
    ├── detection_rules.md
    └── roadmap.md
```

## Roadmap

- [ ] Add unit tests for all eight detection rules
- [ ] Validate complexity metrics against established analysis tools
- [ ] Evaluate results on a broader set of repositories
- [ ] Measure false positives and refine thresholds
- [ ] Improve error handling and reporting
- [ ] Explore data-driven technical-debt prediction as a future research direction

## Development status

This repository is an experimental, actively developing project. Features, thresholds, and report schemas may change. Contributions, issue reports, and suggestions are welcome.

## License

No license has been selected yet. Until a license is added, the default copyright restrictions apply; public visibility does not automatically grant permission to reuse the code.
