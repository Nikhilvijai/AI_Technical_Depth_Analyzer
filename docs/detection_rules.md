# Initial detection rules

The following conditions are implemented in the current analyzer. A rule triggers only when its observed value is strictly greater than its threshold, except combined rules which require both conditions.

| ID | Metric / condition | Threshold |
|---|---|---:|
| AST001 | Function cyclomatic complexity | 10 |
| AST002 | Function cognitive complexity | 15 |
| AST003 | Function maximum nesting depth | 4 |
| AST004 | Function lines of code | 50 |
| GIT001 | File commits in the last 90 days | 10 |
| GIT002 | File churn in the last 90 days | 500 |
| COM001 | Highest function cognitive complexity and file commits in 90 days | 15 and 10 |
| COM002 | Highest function cyclomatic complexity and file churn in 90 days | 10 and 500 |

The complexity metrics are custom approximations and the thresholds are initial heuristics. They should not be interpreted as universally accepted definitions of technical debt or as validated predictors of defects.
