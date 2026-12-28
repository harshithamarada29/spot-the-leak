"""Rule-based checks: they look for leak patterns in the code itself.

Every check is a function that takes two arguments:
    tree:   the script parsed with ast.parse
    source: the script as text
and returns a list of findings. Make each finding with finding(...) below.
Return an empty list when the check finds nothing.

Add every new check to the RULES list at the bottom of this file.
"""
import ast


def finding(type_id, lines, reason):
    """One finding: a leak type, the lines it is on, and a one-sentence reason."""
    return {"type": type_id, "lines": sorted(set(lines)), "reason": reason}


def node_lines(node):
    """Every line a piece of code covers. A call can span several lines."""
    return list(range(node.lineno, node.end_lineno + 1))


def number_value(node):
    """The value of a plain number written in the code, such as -1 or 20. Otherwise None."""
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return None  # not a plain number, for example shift(n)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def check_negative_shift(tree, source):
    """Flag negative shift in features, but not target creation or backtests."""
    found = []
    parents = {}

    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent

    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "shift"):
            continue

        args = list(node.args) + [
            kw.value for kw in node.keywords if kw.arg == "periods"
        ]

        for arg in args:
            value = number_value(arg)
            if value is None or value >= 0:
                continue

            current = node
            skip = False

            while current in parents:
                current = parents[current]

                # Target/label assignment is valid.
                if isinstance(current, (ast.Assign, ast.AnnAssign)):
                    targets = current.targets if isinstance(current, ast.Assign) else [current.target]

                    for target in targets:
                        if isinstance(target, ast.Subscript):
                            key = target.slice
                            if isinstance(key, ast.Constant) and key.value in ("target", "label"):
                                skip = True
                        elif isinstance(target, ast.Name) and target.id in ("target", "label"):
                            skip = True

                    if skip:
                        break

                # Exempt a backtest expression such as signal * ret.shift(-1).
                if isinstance(current, ast.BinOp) and isinstance(current.op, ast.Mult):
                    other = current.left if node in ast.walk(current.right) else current.right
                    if any(isinstance(n, ast.Name) and n.id in ("signal", "position")
                           for n in ast.walk(other)):
                        skip = True
                        break

                if isinstance(current, (ast.FunctionDef, ast.Module)):
                    break

            if not skip:
                found.append(finding(
                    "future_info",
                    node_lines(node),
                    f"shift({value}) puts a later row's value on this row"
                ))

    return found


# Your Week 2 checks go here (WEEK2.md, Step 3).
def check_centered_window(tree, source):
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "rolling":
                for kw in node.keywords:
                    if kw.arg == "center" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        found.append(finding("future_info", node_lines(node),
                                             "Centered rolling window uses future observations"))
    return found


def check_backfill(tree, source):
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "bfill":
                found.append(finding("future_info", node_lines(node),
                                     "Backfill uses a later valid observation to fill earlier missing values"))

            if node.func.attr == "fillna":
                for kw in node.keywords:
                    if kw.arg == "method" and isinstance(kw.value, ast.Constant) and kw.value.value == "bfill":
                        found.append(finding("future_info", node_lines(node),
                                             "Backfill uses future observations to fill missing values"))
    return found

def check_zero_costs(tree, source):
    found = []

    has_strategy_return = False
    has_cost_deduction = False
    has_lagged_signal = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                name = ""
                if isinstance(target, ast.Name):
                    name = target.id.lower()
                elif isinstance(target, ast.Attribute):
                    name = target.attr.lower()

                if any(word in name for word in ("cost", "fee", "commission")):
                    if isinstance(node.value, ast.Constant) and node.value.value == 0:
                        found.append(finding(
                            "zero_costs", node_lines(node),
                            "Transaction costs are explicitly set to zero"
                        ))

        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]

            for target in targets:
                if (isinstance(target, ast.Subscript)
                        and isinstance(target.slice, ast.Constant)
                        and target.slice.value == "strategy_return"):
                    has_strategy_return = True

                    if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Sub):
                        has_cost_deduction = True

                    if isinstance(node, ast.Assign):
                        has_lagged_signal |= any(
                            isinstance(n, ast.Call)
                            and isinstance(n.func, ast.Attribute)
                            and n.func.attr == "shift"
                            for n in ast.walk(node.value)
                        )

    if has_strategy_return and has_lagged_signal and not has_cost_deduction:
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Subscript)
                and isinstance(t.slice, ast.Constant)
                and t.slice.value == "strategy_return"
                for t in node.targets
            ):
                found.append(finding(
                    "zero_costs", node_lines(node),
                    "Backtest uses lagged signals but does not deduct transaction costs"
                ))
                break

    return found


def check_same_bar_trading(tree, source):
    found = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mult):
            continue

        names = []

        for n in ast.walk(node):
            if isinstance(n, ast.Name):
                names.append(n.id.lower())

            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
                if isinstance(n.slice.value, str):
                    names.append(n.slice.value.lower())

        has_signal = any("signal" in name or "position" in name for name in names)
        has_return = any("return" in name or name == "ret" for name in names)

        has_shift = any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr == "shift"
            for n in ast.walk(node)
        )

        if has_signal and has_return and not has_shift:
            found.append(finding(
                "same_bar_trading", node_lines(node),
                "Signal and return are multiplied without a time shift"
            ))

    return found

def check_preprocessing_before_split(tree, source):
    """Flag preprocessing fitted before train-test split."""
    found = []
    split_line = None

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "train_test_split":
                split_line = node.lineno
                break

    if split_line is None:
        return found

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        if isinstance(node.func, ast.Attribute) and node.func.attr in (
            "fit_transform", "fit"
        ):
            if node.lineno < split_line:
                found.append(finding(
                    "preprocessing_before_split",
                    node_lines(node),
                    "Preprocessing is fitted before the train-test split"
                ))

    return found


def check_target_leakage(tree, source):
    """Flag target included in the feature matrix."""
    found = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue

        if not any(isinstance(t, ast.Name) and t.id == "X"
                   for t in node.targets):
            continue

        for child in ast.walk(node.value):
            if isinstance(child, ast.Call):
                func = child.func
                if isinstance(func, ast.Attribute) and func.attr in (
                    "column_stack", "hstack", "concatenate"
                ):
                    names = [n.id for n in ast.walk(child)
                             if isinstance(n, ast.Name)]

                    if "y" in names:
                        found.append(finding(
                            "target_leakage",
                            node_lines(node),
                            "Target variable y is included in the feature matrix X"
                        ))
                        break

    return found


def check_group_leakage(tree, source):
    found = []
    has_groups_in_X = False
    group_lines = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets

            if any(isinstance(t, ast.Name) and t.id == "groups"
                   for t in targets):
                group_lines.extend(node_lines(node))

            if any(isinstance(t, ast.Name) and t.id == "X"
                   for t in targets):
                names = [n.id.lower() for n in ast.walk(node.value)
                         if isinstance(n, ast.Name)]
                if "groups" in names:
                    has_groups_in_X = True

    if has_groups_in_X:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "train_test_split":
                    found.append(finding(
                        "group_leakage",
                        group_lines,
                        "Group identifiers are included in X and ordinary random splitting is used"
                    ))
                    break

    return found

RULES = [
    check_negative_shift,
    check_centered_window,
    check_backfill,
    check_zero_costs,
    check_same_bar_trading,
    check_preprocessing_before_split,
    check_target_leakage,
    check_group_leakage,
]