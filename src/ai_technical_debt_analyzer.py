"""
AI Technical Debt Analyzer - First Version
==========================================
Combines Tree-sitter Python AST metrics, file-level Git churn,
and a rule-based technical-debt detector.

Rules:
AST001: function cyclomatic complexity > 10
AST002: function cognitive complexity > 15
AST003: function maximum nesting depth > 4
AST004: function LOC > 50
GIT001: file commits in last 90 days > 10
GIT002: file churn in last 90 days > 500
COM001: cognitive complexity > 15 AND 90-day commits > 10
COM002: cyclomatic complexity > 10 AND 90-day churn > 500

The custom complexity metrics are first-version approximations, not
a complete Radon/SonarPython implementation. Validate them separately.
"""

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import tree_sitter_python as tspython
from tree_sitter import Language, Parser


# --------------------------- Configuration ---------------------------

THRESHOLDS = {
    "AST001": 10,
    "AST002": 15,
    "AST003": 4,
    "AST004": 50,
    "GIT001": 10,
    "GIT002": 500,
}

PY_LANGUAGE = Language(tspython.language())


# --------------------------- Git utilities ----------------------------

def run_git(repo_path, args, binary=False):
    result = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=not binary,
        encoding=None if binary else "utf-8",
        errors=None if binary else "replace",
    )
    if result.returncode != 0:
        stderr = result.stderr
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"Git command failed: {stderr}")
    return result


def validate_repository(repo_path):
    result = run_git(
        repo_path,
        ["rev-parse", "--is-inside-work-tree"],
    )
    if result.stdout.strip() != "true":
        raise ValueError(f"Not a Git working tree: {repo_path}")


def get_tracked_python_files(repo_path):
    """Return existing, tracked Python files as repository-relative paths."""
    result = run_git(repo_path, ["ls-files", "-z"], binary=True)
    paths = result.stdout.split(b"\0")
    files = []

    for raw_path in paths:
        if not raw_path:
            continue
        rel_path = raw_path.decode("utf-8", errors="surrogateescape")
        if rel_path.lower().endswith(".py"):
            if (Path(repo_path) / Path(rel_path)).is_file():
                files.append(rel_path.replace("\\", "/"))

    return sorted(files)


# ----------------------------- AST helpers ----------------------------

def make_parser():
    return Parser(PY_LANGUAGE)


def get_function_name(node, source):
    name_node = node.child_by_field_name("name")
    if name_node is None:
        return "<anonymous>"
    return source[name_node.start_byte:name_node.end_byte].decode(
        "utf-8", errors="replace"
    )


def node_loc(node, source):
    return len(source[node.start_byte:node.end_byte].splitlines())


def collect_function_nodes(root):
    """Collect top-level, nested, and class-method function definitions."""
    functions = []

    def walk(node):
        for child in node.children:
            if child.type == "function_definition":
                functions.append(child)
                walk(child)
            else:
                walk(child)

    walk(root)
    return functions


def cyclomatic_complexity(root_node):
    """
    Custom Python approximation: base 1 plus if/elif, loops, except,
    ternary expressions, and each individual and/or operator.
    Nested functions/classes are excluded from the current scope.
    """
    score = 1
    decision_nodes = {
        "if_statement",
        "elif_clause",
        "for_statement",
        "while_statement",
        "except_clause",
        "conditional_expression",
    }

    def visit(node, is_root=False):
        nonlocal score

        if not is_root and node.type in {
            "function_definition",
            "class_definition",
        }:
            return

        if node.type in decision_nodes:
            score += 1

        if node.type == "boolean_operator":
            score += sum(
                child.type in {"and", "or"}
                for child in node.children
            )

        for child in node.children:
            visit(child)

    visit(root_node, is_root=True)
    return score


def maximum_nesting_depth(root_node):
    """Maximum nested control-structure depth; elif/else do not add a level."""
    max_depth = 0
    nesting_nodes = {
        "if_statement",
        "for_statement",
        "while_statement",
        "try_statement",
        "except_clause",
        "with_statement",
    }

    def visit(node, depth=0, is_root=False):
        nonlocal max_depth

        if not is_root and node.type in {
            "function_definition",
            "class_definition",
        }:
            return

        current_depth = depth
        if node.type in nesting_nodes:
            current_depth += 1
            max_depth = max(max_depth, current_depth)

        for child in node.children:
            visit(child, current_depth)

    visit(root_node, is_root=True)
    return max_depth


def logical_sequence_count(boolean_node):
    operators = []

    def collect(node):
        for child in node.children:
            if child.type in {"and", "or"}:
                operators.append(child.type)
            else:
                collect(child)

    collect(boolean_node)

    if not operators:
        return 0

    return 1 + sum(
        operators[i] != operators[i - 1]
        for i in range(1, len(operators))
    )


def cognitive_complexity(root_node):
    """
    Custom SonarSource-style approximation. Handles if/elif/else,
    for/while, except, ternary expressions, and logical operator sequences.
    It is not a complete SonarPython clone.
    """
    score = 0

    def visit_boolean_operands(node, nesting):
        for child in node.children:
            if child.type == "boolean_operator":
                visit_boolean_operands(child, nesting)
            else:
                visit(child, nesting)

    def visit(node, nesting=0, is_root=False):
        nonlocal score

        node_type = node.type

        if not is_root and node_type in {
            "function_definition",
            "class_definition",
        }:
            return

        if node_type == "if_statement":
            score += 1 + nesting

            for child in node.children:
                if child.type == "block":
                    for statement in child.children:
                        visit(statement, nesting + 1)

                elif child.type == "elif_clause":
                    score += 1
                    for subchild in child.children:
                        if subchild.type == "block":
                            for statement in subchild.children:
                                visit(statement, nesting + 1)
                        else:
                            visit(subchild, nesting)

                elif child.type == "else_clause":
                    score += 1
                    for subchild in child.children:
                        if subchild.type == "block":
                            for statement in subchild.children:
                                visit(statement, nesting + 1)
                        else:
                            visit(subchild, nesting)

                else:
                    visit(child, nesting)
            return

        if node_type in {"for_statement", "while_statement"}:
            score += 1 + nesting
            for child in node.children:
                if child.type == "block":
                    for statement in child.children:
                        visit(statement, nesting + 1)
                else:
                    visit(child, nesting)
            return

        if node_type == "try_statement":
            for child in node.children:
                if child.type == "except_clause":
                    score += 1 + nesting
                    for subchild in child.children:
                        if subchild.type == "block":
                            for statement in subchild.children:
                                visit(statement, nesting + 1)
                        else:
                            visit(subchild, nesting)
                else:
                    visit(child, nesting)
            return

        if node_type == "conditional_expression":
            score += 1 + nesting
            for child in node.children:
                visit(child, nesting + 1)
            return

        if node_type == "boolean_operator":
            score += logical_sequence_count(node)
            visit_boolean_operands(node, nesting)
            return

        for child in node.children:
            visit(child, nesting)

    visit(root_node, nesting=0, is_root=True)
    return score


def calculate_ast_metrics(file_path):
    source = Path(file_path).read_bytes()
    tree = make_parser().parse(source)
    root = tree.root_node

    functions = []
    for function in collect_function_nodes(root):
        functions.append({
            "name": get_function_name(function, source),
            "start_line": function.start_point.row + 1,
            "end_line": function.end_point.row + (
                1 if function.end_point.column > 0 else 0
            ),
            "LOC": node_loc(function, source),
            "cyclomatic_complexity": cyclomatic_complexity(function),
            "max_nesting_depth": maximum_nesting_depth(function),
            "cognitive_complexity": cognitive_complexity(function),
        })

    return {
        "language": "python",
        "LOC": len(source.splitlines()),
        "parse_has_error": root.has_error,
        "module_level_complexity": cyclomatic_complexity(root),
        "max_nesting_depth": maximum_nesting_depth(root),
        "module_cognitive_complexity": cognitive_complexity(root),
        "function_count": len(functions),
        "functions": functions,
    }


# -------------------------- Commit classification ---------------------

BUG_PATTERN = re.compile(
    r"\b(fix|bug|hotfix|patch|resolve|issue|defect|bugfix)\b",
    re.IGNORECASE,
)
FEATURE_PATTERN = re.compile(
    r"\b(feat|feature|add|implement|new|support|create)\b",
    re.IGNORECASE,
)
REFACTOR_PATTERN = re.compile(
    r"\b(refactor|clean|cleanup|restructure|optimize|perf|chore|style)\b",
    re.IGNORECASE,
)


def classify_commit(subject):
    # Classification is heuristic; bug-fix terms take precedence.
    if BUG_PATTERN.search(subject):
        return "bug_fix_commits"
    if FEATURE_PATTERN.search(subject):
        return "feature_commits"
    if REFACTOR_PATTERN.search(subject):
        return "refactoring_commits"
    return "other_commits"


# ----------------------------- Git metrics ----------------------------

def calculate_git_metrics(repo_path, file_path):
    """Calculate non-merge Git history for one repository-relative file."""
    now = datetime.now(timezone.utc)
    cutoffs = {
        "last_30_days": now - timedelta(days=30),
        "last_90_days": now - timedelta(days=90),
        "last_180_days": now - timedelta(days=180),
    }

    metrics = {
        "total_commits": 0,
        "total_insertions": 0,
        "total_deletions": 0,
        "total_churn": 0,
        "change_frequency": None,
        "contributor_count": 0,
        "first_commit": None,
        "last_modified": None,
        "time_based_churn": {
            name: {
                "commits": 0,
                "insertions": 0,
                "deletions": 0,
                "churn": 0,
            }
            for name in cutoffs
        },
        "contributors": [],
        "commit_classification": {
            "bug_fix_commits": 0,
            "feature_commits": 0,
            "refactoring_commits": 0,
            "other_commits": 0,
        },
    }

    result = run_git(
        repo_path,
        [
            "log",
            "--no-merges",
            "--follow",
            "--numstat",
            "--format=COMMIT_START|%H|%an|%ae|%ct|%s",
            "--",
            file_path,
        ],
    )

    contributors = {}
    commit_dates = []
    current_commit = None

    for raw_line in result.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line.startswith("COMMIT_START|"):
            parts = line.split("|", 5)
            if len(parts) != 6:
                current_commit = None
                continue

            _, commit_hash, author_name, author_email, timestamp, subject = parts
            commit_date = datetime.fromtimestamp(
                int(timestamp), tz=timezone.utc
            )
            commit_dates.append(commit_date)

            author_key = author_email.lower() or author_name.lower()
            current_commit = {
                "hash": commit_hash,
                "author_key": author_key,
                "date": commit_date,
            }

            metrics["total_commits"] += 1
            metrics["commit_classification"][classify_commit(subject)] += 1

            if author_key not in contributors:
                contributors[author_key] = {
                    "name": author_name,
                    "email": author_email,
                    "commits": 0,
                    "insertions": 0,
                    "deletions": 0,
                    "churn": 0,
                }
            contributors[author_key]["commits"] += 1

            for window_name, cutoff in cutoffs.items():
                if commit_date >= cutoff:
                    metrics["time_based_churn"][window_name]["commits"] += 1

        elif current_commit is not None:
            stat_parts = line.split("\t", 2)
            if len(stat_parts) != 3:
                continue

            insertions_text, deletions_text, _changed_path = stat_parts
            insertions = (
                int(insertions_text) if insertions_text.isdigit() else 0
            )
            deletions = (
                int(deletions_text) if deletions_text.isdigit() else 0
            )
            churn = insertions + deletions

            metrics["total_insertions"] += insertions
            metrics["total_deletions"] += deletions
            metrics["total_churn"] += churn

            contributor = contributors[current_commit["author_key"]]
            contributor["insertions"] += insertions
            contributor["deletions"] += deletions
            contributor["churn"] += churn

            for window_name, cutoff in cutoffs.items():
                if current_commit["date"] >= cutoff:
                    window = metrics["time_based_churn"][window_name]
                    window["insertions"] += insertions
                    window["deletions"] += deletions
                    window["churn"] += churn

    metrics["contributors"] = sorted(
        contributors.values(),
        key=lambda item: item["churn"],
        reverse=True,
    )
    metrics["contributor_count"] = len(contributors)

    if commit_dates:
        oldest = min(commit_dates)
        newest = max(commit_dates)
        metrics["first_commit"] = oldest.isoformat()
        metrics["last_modified"] = newest.isoformat()

        # Average intervals per week. A single commit or same-time commits
        # do not provide enough history for a meaningful rate.
        if len(commit_dates) >= 2:
            duration_days = (newest - oldest).total_seconds() / 86400
            if duration_days > 0:
                metrics["change_frequency"] = round(
                    (len(commit_dates) - 1) / (duration_days / 7), 2
                )

    return metrics


# --------------------------- Rule engine -------------------------------

def make_finding(
    rule_id, category, title, severity, description,
    metric, observed_value, threshold, scope, location=None
):
    return {
        "rule_id": rule_id,
        "category": category,
        "title": title,
        "severity": severity,
        "description": description,
        "metric": metric,
        "observed_value": observed_value,
        "threshold": threshold,
        "scope": scope,
        "location": location,
    }


def ast_severity(rule_id, value):
    if rule_id == "AST001":
        return "critical" if value > 20 else "high"
    if rule_id == "AST002":
        return "critical" if value > 30 else "high"
    if rule_id == "AST003":
        return "high" if value > 6 else "medium"
    if rule_id == "AST004":
        return "high" if value > 100 else "medium"
    return "medium"


def detect_ast_rules(ast_metrics):
    findings = []

    for function in ast_metrics["functions"]:
        location = {
            "function": function["name"],
            "start_line": function["start_line"],
            "end_line": function["end_line"],
        }

        checks = [
            (
                "AST001", "cyclomatic_complexity",
                "High Cyclomatic Complexity", "Code Complexity",
                "The function has many independent execution paths.",
            ),
            (
                "AST002", "cognitive_complexity",
                "High Cognitive Complexity", "Code Complexity",
                "The function may be difficult to understand because of its control flow.",
            ),
            (
                "AST003", "max_nesting_depth",
                "Deeply Nested Function", "Code Complexity",
                "The function contains deeply nested control structures.",
            ),
            (
                "AST004", "LOC",
                "Long Function", "Maintainability",
                "The function is longer than the configured LOC threshold.",
            ),
        ]

        for rule_id, metric_name, title, category, description in checks:
            value = function[metric_name]
            threshold = THRESHOLDS[rule_id]

            if value > threshold:
                findings.append(make_finding(
                    rule_id=rule_id,
                    category=category,
                    title=title,
                    severity=ast_severity(rule_id, value),
                    description=description,
                    metric=metric_name,
                    observed_value=value,
                    threshold=threshold,
                    scope="function",
                    location=location,
                ))

    return findings


def detect_git_rules(git_metrics):
    findings = []
    recent = git_metrics["time_based_churn"]["last_90_days"]
    commits_90 = recent["commits"]
    churn_90 = recent["churn"]

    if commits_90 > THRESHOLDS["GIT001"]:
        findings.append(make_finding(
            "GIT001",
            "Git Instability",
            "Frequently Modified File",
            "high" if commits_90 > 20 else "medium",
            "The file has been modified by many commits in the last 90 days.",
            "last_90_days.commits",
            commits_90,
            THRESHOLDS["GIT001"],
            "file",
        ))

    if churn_90 > THRESHOLDS["GIT002"]:
        findings.append(make_finding(
            "GIT002",
            "Git Instability",
            "High Recent Code Churn",
            "high" if churn_90 > 1000 else "medium",
            "The file has a high number of inserted and deleted lines in the last 90 days.",
            "last_90_days.churn",
            churn_90,
            THRESHOLDS["GIT002"],
            "file",
        ))

    return findings


def detect_combined_rules(ast_metrics, git_metrics):
    findings = []
    functions = ast_metrics["functions"]

    if not functions:
        return findings

    most_cognitive = max(
        functions, key=lambda item: item["cognitive_complexity"]
    )
    most_cyclomatic = max(
        functions, key=lambda item: item["cyclomatic_complexity"]
    )

    recent = git_metrics["time_based_churn"]["last_90_days"]
    commits_90 = recent["commits"]
    churn_90 = recent["churn"]

    # COM001: high cognitive complexity + frequent recent modifications.
    cognitive = most_cognitive["cognitive_complexity"]
    if cognitive > THRESHOLDS["AST002"] and commits_90 > THRESHOLDS["GIT001"]:
        findings.append(make_finding(
            "COM001",
            "Combined Risk",
            "Complex and Frequently Modified Code",
            "critical" if cognitive > 30 and commits_90 > 20 else "high",
            "The file contains a cognitively complex function and has been modified frequently in the last 90 days.",
            "cognitive_complexity + last_90_days.commits",
            {
                "function": most_cognitive["name"],
                "cognitive_complexity": cognitive,
                "commits_last_90_days": commits_90,
            },
            {
                "cognitive_complexity": THRESHOLDS["AST002"],
                "commits_last_90_days": THRESHOLDS["GIT001"],
            },
            "file",
            {
                "function": most_cognitive["name"],
                "start_line": most_cognitive["start_line"],
                "end_line": most_cognitive["end_line"],
            },
        ))

    # COM002: high cyclomatic complexity + high recent churn.
    cyclomatic = most_cyclomatic["cyclomatic_complexity"]
    if cyclomatic > THRESHOLDS["AST001"] and churn_90 > THRESHOLDS["GIT002"]:
        findings.append(make_finding(
            "COM002",
            "Combined Risk",
            "High Complexity and Churn",
            "critical" if cyclomatic > 20 and churn_90 > 1000 else "high",
            "The file contains a function with high cyclomatic complexity and has experienced substantial recent code churn.",
            "cyclomatic_complexity + last_90_days.churn",
            {
                "function": most_cyclomatic["name"],
                "cyclomatic_complexity": cyclomatic,
                "churn_last_90_days": churn_90,
            },
            {
                "cyclomatic_complexity": THRESHOLDS["AST001"],
                "churn_last_90_days": THRESHOLDS["GIT002"],
            },
            "file",
            {
                "function": most_cyclomatic["name"],
                "start_line": most_cyclomatic["start_line"],
                "end_line": most_cyclomatic["end_line"],
            },
        ))

    return findings


def summarize_findings(findings):
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for finding in findings:
        severity = finding["severity"]
        if severity in counts:
            counts[severity] += 1

    if counts["critical"]:
        overall = "critical"
    elif counts["high"]:
        overall = "high"
    elif counts["medium"]:
        overall = "medium"
    elif counts["low"]:
        overall = "low"
    else:
        overall = "no_findings"

    return {
        "total_findings": len(findings),
        "severity_counts": counts,
        "overall_severity": overall,
    }


def run_rule_engine(ast_metrics, git_metrics):
    findings = []
    findings.extend(detect_ast_rules(ast_metrics))
    findings.extend(detect_git_rules(git_metrics))
    findings.extend(detect_combined_rules(ast_metrics, git_metrics))

    return {
        "findings": findings,
        "summary": summarize_findings(findings),
    }


# ----------------------- Repository integration -----------------------

def analyze_repository(repo_path):
    repo_path = os.path.abspath(repo_path)
    validate_repository(repo_path)
    files = get_tracked_python_files(repo_path)

    results = {
        "repository": repo_path,
        "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
        "total_files_analyzed": 0,
        "files": {},
        "repository_summary": {
            "total_findings": 0,
            "severity_counts": {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
            },
        },
    }

    for relative_path in files:
        absolute_path = os.path.join(repo_path, relative_path)
        print(f"Analyzing {relative_path} ...")

        try:
            ast_metrics = calculate_ast_metrics(absolute_path)
            git_metrics = calculate_git_metrics(repo_path, relative_path)
            debt_analysis = run_rule_engine(ast_metrics, git_metrics)

            results["files"][relative_path] = {
                "static_analysis": ast_metrics,
                "git_analysis": git_metrics,
                "technical_debt_analysis": debt_analysis,
            }

            results["total_files_analyzed"] += 1
            summary = debt_analysis["summary"]
            results["repository_summary"]["total_findings"] += (
                summary["total_findings"]
            )

            for severity, count in summary["severity_counts"].items():
                results["repository_summary"]["severity_counts"][severity] += count

        except Exception as exc:
            results["files"][relative_path] = {
                "analysis_error": str(exc)
            }
            print(f"  ERROR: {exc}")

    return results


# -------------------------------- Main ---------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Analyze tracked Python files for technical-debt indicators."
    )
    parser.add_argument(
        "repository",
        help="Path to the Git repository you want to analyze.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="technical_debt_report.json",
        help="JSON report output path (default: ./technical_debt_report.json).",
    )
    args = parser.parse_args()

    analysis_results = analyze_repository(args.repository)
    output_path = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as output_file:
        json.dump(
            analysis_results,
            output_file,
            indent=4,
            ensure_ascii=False,
        )

    print("\nAnalysis completed.")
    print(f"Files analyzed: {analysis_results['total_files_analyzed']}")
    print(
        "Total findings:",
        analysis_results["repository_summary"]["total_findings"],
    )
    print(f"JSON saved to: {output_path}")


if __name__ == "__main__":
    main()
