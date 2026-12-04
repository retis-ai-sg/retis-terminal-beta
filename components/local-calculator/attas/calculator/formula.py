"""Formulas the AI Phema Designer creates (Alvin, 2026-11-25: calculations "derived or created in the designer", kept
like blocks; the Calculator runs them on each call and stores nothing).

A formula is up to six steps, each one of the published calculations over the mapped inputs or earlier steps, then one
expression over the inputs and the steps. The expression uses phemacast's bounded numeric expressions (no eval, imports,
attributes or generated code). A step that gives several columns names the one it keeps. Results that are not finite
numbers are unavailable.
"""
import ast

import numpy as np
from phemacast.producer.expressions import FUNCTIONS, evaluate, parse

from .catalog import CALCULATIONS, FORMULA_ROLES, resolve_parameters

RESERVED = set(FORMULA_ROLES) | set(FUNCTIONS) | {'null', 'and', 'or', 'not'}


def names(expression):
    """The inputs and steps an expression reads."""
    tree = parse(expression)
    called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and id(node) not in called} - {'null'}


def check(parameters):
    """The formula's steps with their parameters resolved, or ValueError saying what is wrong."""
    defined, steps = set(FORMULA_ROLES), []
    for step in parameters.get('steps') or []:
        name, calculation = step['id'], step['calculation']
        if name in RESERVED or name in defined:
            raise ValueError(f'Formula step {name} needs a name of its own (not an input, a function or an earlier step).')
        spec = CALCULATIONS[calculation]
        roles = set(step['inputs'])
        if not set(spec['inputs']) <= roles or roles - set(spec.get('optional_inputs', [])) != set(spec['inputs']):
            raise ValueError(f'Formula step {name}: {calculation} takes inputs {", ".join(spec["inputs"])}.')
        unknown = sorted(set(step['inputs'].values()) - defined)
        if unknown:
            raise ValueError(f'Formula step {name} reads {", ".join(unknown)}, which no input or earlier step defines.')
        resolved = resolve_parameters(calculation, step.get('parameters') or {})
        if len(spec['columns']) > 1 and not resolved.get('component'):
            raise ValueError(f'Formula step {name}: choose which {calculation} output it keeps ({", ".join(spec["columns"])}).')
        steps.append({**step, 'parameters': resolved})
        defined.add(name)
    unknown = sorted(names(parameters['expression']) - defined)
    if unknown:
        raise ValueError(f'The formula reads {", ".join(unknown)}, which no input or step defines.')
    return steps


def run(parameters, data, series):
    """The formula over aligned input arrays; `series` is the Calculator's own calculation function."""
    length = len(next(iter(data.values())))
    values = dict(data)
    for step in parameters.get('steps') or []:
        inputs = {role: values[source] for role, source in step['inputs'].items()}
        values[step['id']] = next(iter(series(step['calculation'], inputs, step['parameters']).values()))
    missing = sorted(names(parameters['expression']) - set(values))
    if missing:
        raise ValueError(f'The formula reads {", ".join(missing)}; map those inputs.')
    result = np.asarray(evaluate(parameters['expression'], values), dtype=float)
    if result.ndim == 0:
        result = np.full(length, float(result))
    if result.shape != (length,):
        raise ValueError('A formula gives one value for each observation.')
    return np.where(np.isfinite(result), result, np.nan)
