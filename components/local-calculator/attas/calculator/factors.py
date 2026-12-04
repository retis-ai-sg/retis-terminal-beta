"""The order and parameters of a plan's factors: what the engine needs to evaluate one, with no request contracts.

Kept apart from contracts.py so the Local Calculator (attas/calculator/local) runs the engine with only this package,
phemacast and prompits.
"""
import ast
from phemacast.producer.expressions import parse, FUNCTIONS
from .catalog import CALCULATIONS, resolve_parameters


def factor_order(strategy):
    factors = strategy["factors"]
    dependencies = {}
    for name, factor in factors.items():
        if "source" in factor:
            deps = set()
        elif "transform" in factor:
            deps = set(factor.get('inputs',{}).values()) if 'inputs' in factor else {factor['input']}
            validate_factor(factor)
        else:
            tree = parse(factor["expression"])
            deps = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} - set(FUNCTIONS) - {"null"}
        if deps - factors.keys():
            raise ValueError("Undefined factor dependency: " + ", ".join(sorted(deps - factors.keys())))
        dependencies[name] = deps
    ordered = []
    while dependencies:
        ready = sorted(name for name, deps in dependencies.items() if not deps)
        if not ready:
            raise ValueError("Strategy factors contain a dependency cycle.")
        for name in ready:
            ordered.append(name)
            del dependencies[name]
        for deps in dependencies.values():
            deps.difference_update(ready)
    return ordered


def factor_parameters(factor):
    parameters=dict(factor.get('parameters',{}))
    for key in ('period','stddev'):
        if key in factor:
            if key in parameters and parameters[key]!=factor[key]:raise ValueError('Conflicting '+key+' parameters.')
            parameters[key]=factor[key]
    return resolve_parameters(factor['transform'],parameters)


def validate_factor(factor):
    name=factor['transform'];parameters=factor_parameters(factor);spec=CALCULATIONS[name]
    roles=set(factor.get('inputs',{})) if 'inputs' in factor else {'value'}
    required=set(spec['inputs']) if name!='linear_combination' else {k for k,v in parameters['weights'].items() if v}
    if not required<=roles:raise ValueError(name+' requires inputs: '+', '.join(sorted(required)))
    if name!='linear_combination' and roles-set(spec.get('optional_inputs',[]))!=required:raise ValueError('Unexpected '+name+' input mappings.')
    if len(spec['columns'])>1 and not parameters.get('component'):raise ValueError('Select one '+name+' output component for each named factor.')
    return parameters
