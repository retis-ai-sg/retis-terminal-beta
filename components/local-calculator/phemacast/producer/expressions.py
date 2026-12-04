"""Bounded numeric expressions. No eval, imports, attributes or generated code."""
import ast
import operator

import numpy as np


def lag(values, periods=1):
    values = np.asarray(values, dtype=float)
    if values.ndim != 1:
        raise ValueError('lag requires a one-dimensional series, not a scalar parameter. '
                         'For numerical history tests, supply provider observations in case.input_rows.')
    periods = int(periods)
    if not 0 <= periods <= 1000:
        raise ValueError("Lag must be between zero and 1000.")
    return values.copy() if periods == 0 else np.concatenate([np.full(min(periods, len(values)), np.nan), values[:max(0, len(values)-periods)]])


def wilder(values, period):
    period = int(period)
    if not 1 <= period <= 1000:
        raise ValueError("Smoothing period must be between one and 1000.")
    values = np.asarray(values, dtype=float)
    result = np.full(len(values), np.nan)
    # Leading missing values are expected after diff. Interior gaps restart seed.
    seed = []
    previous = None
    for i, value in enumerate(values):
        if not np.isfinite(value):
            seed, previous = [], None
            continue
        if previous is None:
            seed.append(value)
            if len(seed) < period:
                continue
            previous = float(np.mean(seed))
        else:
            previous = (previous * (period-1) + value) / period
        result[i] = previous
    return result


def power(base, exponent):
    exponent = np.asarray(exponent)
    if not np.all(np.isfinite(exponent)) or np.any(np.abs(exponent) > 100):
        raise ValueError('Power exponent must be finite and between -100 and 100.')
    return np.power(np.asarray(base, dtype=float), exponent)


def normal_cdf(value):
    from math import erf
    values = np.asarray(value, dtype=float)
    return (1 + np.vectorize(erf, otypes=[float])(values / np.sqrt(2))) / 2


def exponential(value):
    values = np.asarray(value, dtype=float)
    if np.any(np.abs(values[np.isfinite(values)]) > 700):
        raise ValueError('Exponential input exceeds the numeric bound.')
    return np.exp(values)


FUNCTIONS = {"lag": lag, "diff": lambda x: np.asarray(x)-lag(x), "wilder": wilder,
             "maximum": np.maximum, "minimum": np.minimum, "abs": np.abs,
             "where": np.where, "isfinite": np.isfinite, "sqrt": np.sqrt,
             "sum": np.sum, "mean": np.mean, "log": np.log,
             "exp": exponential,
             "power": power, "normal_cdf": normal_cdf}
BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: np.divide, ast.Mod: lambda a, b: np.remainder(a, b, dtype=float)}
CMP = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt,
       ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}


def parse(expression):
    if not isinstance(expression, str) or not 1 <= len(expression) <= 2000:
        raise ValueError("Expression length is invalid.")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        hint = (" Use and/or/not as operators: condition_a and condition_b, "
                "condition_a or condition_b, not condition_a. "
                "and(...) and or(...) are not functions. "
                "JavaScript operators &&, || and ! are unsupported.")
        raise ValueError(f"Invalid numeric expression syntax at column {exc.offset}.{hint}") from exc
    nodes = list(ast.walk(tree))
    if len(nodes) > 180:
        raise ValueError("Expression is too complex.")
    for node in nodes:
        if not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare,
            ast.Name, ast.Load, ast.Constant, ast.Call, ast.And, ast.Or, ast.Not, ast.USub, ast.UAdd,
            *BIN, *CMP)):
            raise ValueError("Unsupported expression syntax.")
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS or node.keywords):
            raise ValueError("Only registered numeric functions may be called.")
        if isinstance(node, ast.Constant) and (type(node.value) not in (int, float, bool) or abs(node.value) > 1e12):
            raise ValueError("Only bounded numeric constants are supported.")
    return tree


def calculation_order(calculations):
    """JSON objects have no durable order; infer the expression dependency DAG."""
    if 'null' in calculations:
        raise ValueError("The calculation name null is reserved for missing values.")
    remaining = {name: {node.id for node in ast.walk(parse(expression))
                       if isinstance(node, ast.Name) and node.id in calculations}
                 for name, expression in calculations.items()}
    ordered = []
    while remaining:
        ready = sorted(name for name, dependencies in remaining.items() if not dependencies)
        if not ready:
            raise ValueError("Formula calculations contain a dependency cycle.")
        for name in ready:
            ordered.append(name)
            del remaining[name]
        for dependencies in remaining.values(): dependencies.difference_update(ready)
    return ordered


def evaluate(expression, context):
    tree = parse(expression)
    def visit(node):
        if isinstance(node, ast.Expression): return visit(node.body)
        if isinstance(node, ast.Constant): return node.value
        if isinstance(node, ast.Name):
            if node.id == 'null': return np.nan
            if node.id not in context: raise ValueError("Unknown expression input: " + node.id)
            return context[node.id]
        if isinstance(node, ast.BinOp): return BIN[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp):
            fn = {ast.Not: np.logical_not, ast.USub: operator.neg, ast.UAdd: operator.pos}[type(node.op)]
            return fn(visit(node.operand))
        if isinstance(node, ast.BoolOp):
            result = visit(node.values[0])
            for operand in node.values[1:]:
                result = (np.logical_and if isinstance(node.op, ast.And) else np.logical_or)(result, visit(operand))
            return result
        if isinstance(node, ast.Compare):
            left, result = visit(node.left), True
            for op, right_node in zip(node.ops, node.comparators):
                right = visit(right_node)
                result = np.logical_and(result, CMP[type(op)](left, right))
                left = right
            return result
        if isinstance(node, ast.Call): return FUNCTIONS[node.func.id](*(visit(arg) for arg in node.args))
        raise ValueError("Unsupported expression.")
    with np.errstate(divide="ignore", invalid="ignore"):
        return visit(tree)
