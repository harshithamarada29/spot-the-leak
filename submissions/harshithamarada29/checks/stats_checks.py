"""Statistical checks: they find a number in the code (test rows, trades or tries)
and compare it with the project thresholds. PRIMER Part 4 explains the thresholds.

The checks work the same way as in rules.py: each takes (tree, source) and
returns a list of findings. Add every new check to STATS_CHECKS at the bottom.
"""
import ast
import math

from rules import finding, node_lines, number_value

MIN_TEST_ROWS = 100  # tiny_eval_set: fewer test rows than this
MIN_TRADES = 30      # tiny_eval_set: fewer trades than this
MIN_TRIES = 20       # best_of_many: the best of this many tries or more


def margin_of_error(accuracy, n):
    """Rough 95% margin of error for an accuracy measured on n rows (PRIMER 4.2)."""
    return 2 * math.sqrt(accuracy * (1 - accuracy) / n)


def check_small_test_size(tree, source):
    """Flag test sets with fewer than 100 rows, including fractional test_size."""
    found = []

    # Find known dataset size, e.g. make_classification(n_samples=500).
    n_samples = None

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg == "n_samples":
                    value = number_value(kw.value)
                    if isinstance(value, int) and value > 0:
                        n_samples = value
                        break
        if n_samples is not None:
            break

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        for kw in node.keywords:
            if kw.arg != "test_size":
                continue

            value = number_value(kw.value)
            if value is None or value <= 0:
                continue

            if isinstance(value, int):
                test_rows = value
            elif isinstance(value, float) and value < 1 and n_samples is not None:
                test_rows = math.ceil(n_samples * value)
            else:
                continue

            if test_rows < MIN_TEST_ROWS:
                points = 100 * margin_of_error(0.8, test_rows)
                found.append(finding(
                    "tiny_eval_set",
                    node_lines(node),
                    f"only {test_rows} test rows: an 80% score could be "
                    f"off by about {points:.0f} points"
                ))

    return found


# Your Week 2 checks go here (WEEK2.md, Step 4).

def check_small_trade_count(tree, source):
    """tiny_eval_set: flag backtests evaluated on fewer than 30 trades."""
    found = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("sum", "count"):
                # Look for an explicit small trade threshold.
                for arg in node.args:
                    value = number_value(arg)
                    if isinstance(value, int) and 0 < value < MIN_TRADES:
                        found.append(finding(
                            "tiny_eval_set", node_lines(node),
                            f"Only {value} trades are used for evaluation"
                        ))

    return found


def check_many_tries(tree, source):
    """best_of_many: flag 20+ repeated attempts when the best result is selected."""
    found = []

    has_best_selection = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id in ("max", "sorted")
        for node in ast.walk(tree)
    )

    has_best_variable = any(
        isinstance(node, ast.Name) and
        ("best" in node.id.lower() or "score" in node.id.lower())
        for node in ast.walk(tree)
    )

    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.While)):
            loop_count = None

            if isinstance(node, ast.For) and isinstance(node.iter, ast.Call):
                if isinstance(node.iter.func, ast.Name) and node.iter.func.id == "range":
                    if node.iter.args:
                        loop_count = number_value(node.iter.args[-1])

            if loop_count is not None and loop_count >= MIN_TRIES:
                if has_best_selection or has_best_variable:
                    found.append(finding(
                        "best_of_many", node_lines(node),
                        f"Code tries {loop_count} or more configurations and selects the best result"
                    ))

    return found

def check_test_used_for_selection(tree, source):
    """Flag model selection using test-set scores inside repeated loops."""
    found = []

    for loop in ast.walk(tree):
        if not isinstance(loop, (ast.For, ast.While)):
            continue

        loop_nodes = list(ast.walk(loop))
        has_test_data = any(
            isinstance(n, ast.Name) and n.id in ("y_test", "X_test")
            for n in loop_nodes
        )

        has_best_selection = any(
            isinstance(n, ast.Name) and
            ("best_score" in n.id.lower() or "best_model" in n.id.lower())
            for n in loop_nodes
        )

        if not (has_test_data and has_best_selection):
            continue

        for node in loop_nodes:
            if not isinstance(node, ast.Assign):
                continue

            uses_test_score = any(
                isinstance(n, ast.Name) and n.id == "y_test"
                for n in ast.walk(node.value)
            )

            if uses_test_score:
                found.append(finding(
                    "test_used_for_selection",
                    node_lines(node),
                    "Test-set score is calculated inside a loop used to select the best model"
                ))
                break

    return found

STATS_CHECKS = [
    check_small_test_size,
    check_small_trade_count,
    check_many_tries,
    check_test_used_for_selection,
]
