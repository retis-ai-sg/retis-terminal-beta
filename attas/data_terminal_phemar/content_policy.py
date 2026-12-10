"""Per-Browser policies persist in server workspaces, outside publications."""
import copy
from fastapi import HTTPException
from phemacast.core.composition import walk_compositions, validate_reference, reference_paths

POLICY_FIELDS={'refresh','maxAgeSeconds','timeoutSeconds','onFailure'}

def validate_overrides(phema,values):
    if not isinstance(values,dict) or len(values)>256:raise HTTPException(422,'Invalid content refresh overrides.')
    from .source_choice import DEFAULT_KEY, FIELD, SOURCES, clean_block, clean_default, declared, split
    refs=reference_paths(phema);result={}
    for path,policy in values.items():
        if path==DEFAULT_KEY:
            # The Phema's default source for each schema and whether blocks show their sources.
            kept=clean_default(policy)
            if kept:result[path]=kept
            continue
        if path not in refs:continue
        if not isinstance(policy,dict) or set(policy)-POLICY_FIELDS-{FIELD,SOURCES}:raise HTTPException(422,'Invalid content policy.')
        if SOURCES in policy and not declared(refs[path]):raise HTTPException(422,'Only a page that declares its data models keeps sources by schema.')
        try:validate_reference(split({**refs[path],**{k:v for k,v in policy.items() if k!=SOURCES}})[0])
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        kept=copy.deepcopy({k:v for k,v in policy.items() if k!=SOURCES})
        if SOURCES in policy and (sources:=clean_block(refs[path],policy)):kept[SOURCES]=sources
        if kept:result[path]=kept
    return result

def effective(phema,overrides):
    """The Phema as its blocks read it: each reference with its refresh settings and, for a data panel, its source (its
    own choice, or the Phema default for its schema as a fallback). A page's sources by schema stay out of the
    reference: the Terminal passes them to the page."""
    from .source_choice import DEFAULT_FIELD, DEFAULT_KEY, FIELD, SOURCES, choosable, phema_defaults
    defaults,_=phema_defaults(overrides)
    result=copy.deepcopy(phema)
    for path,current in walk_compositions(result):
        current.get('meta',{}).pop('publication',None)
        for node in current['sections']:
            for composition in node['content']:
                if composition.get('type')!='phemacast:composition':continue
                for ref in composition.get('references',[]):
                    key='/'.join(filter(None,(path,ref['id'])))
                    if key in overrides:ref.update(copy.deepcopy({k:v for k,v in overrides[key].items() if k!=SOURCES}))
                    if choosable(ref) and not ref.get(FIELD) and defaults.get(ref['inputs']['target_model']['id']):
                        ref[DEFAULT_FIELD]=defaults[ref['inputs']['target_model']['id']]
    return result
