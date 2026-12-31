"""One publisher-owned interaction contract; no application semantics.

Operation resources reuse Prompits' registry grammar. The view manifest adds
presentation, closed bindings and disclosure policy; declarations are not grants.
"""
from copy import deepcopy
import hashlib
import ipaddress
import re
from urllib.parse import urlsplit
from jsonschema import Draft202012Validator
from prompits.core.capabilities import canonical, digest, validate_requirement, validate_definition
from prompits.core.operation_contracts import validate_operation
from prompits.core.resource_registry import validate_ref

CAPABILITY = {'id': 'phemacast:agent-view', 'version': '1.0.0',
    'features': ['pinned-release', 'typed-operations', 'scoped-grants', 'dependencies',
        'revision', 'idempotency', 'status-recovery', 'theme-language', 'selected-refresh',
        'jobs', 'streams', 'snapshots']}
CONFINED_CAPABILITY = {**CAPABILITY, 'version':'1.1.0', 'features': ['pinned-release','typed-operations','scoped-grants','revision','idempotency','status-recovery','theme-language','selected-refresh','snapshots','dependencies','image-selection']}
PROTOCOL = 'phemacast:agent-view-message/1'
MANIFEST = 'phemacast:agent-view-manifest/1'
HASH = re.compile(r'^[a-f0-9]{64}$')
ID = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]{0,127}$')
LOCAL = re.compile(r'^/[A-Za-z0-9_./:-]{1,255}$')
EFFECT_KEYS = {'writesState','externalSend','paidExecution','startsJob','opensStream'}
# Actions an owner offers to AI apps in its view (manifest extension). The view's own code runs each one in its frame.
AI_ACTIONS = 'phemacast:ai-actions'
AI_ACTION_ID = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
AI_ACTION_EFFECTS = ('read','view','edit','run','schedule','delete','send')
# Words an owner puts on some of those actions for the container to act on, beside the actions so that a container from
# before them still accepts the view: {version, marks: {action id: [word, ...]}}. The container says what each word means.
AI_ACTION_MARKS = 'phemacast:ai-action-marks'
AI_MARK = re.compile(r'^[a-z][a-z0-9-]{0,31}$')
# The view's own UI catalog (the same `phemacast:ui` format a Phema's names use): English text -> {language: text}. The
# container picks its language's entry when it shows an AI action's title to the person (the Allow and points cards, the
# "changed" note), so a Chinese Terminal never asks to allow an English action name. Every AI action title needs an
# entry in each of the container's other languages; English is the title itself.
UI = 'phemacast:ui'
# A view that takes the live rows its owner's answers name (phemacast:live/1). Only a view that declares it is given a
# live stream: each one holds a connection for as long as the view is open, and a browser keeps only six per host.
LIVE_ROWS = 'phemacast:live-rows'
LIVE_ROWS_DECLARATION = {'version': '1.0.0'}
# A view that takes the entries its owner's answers subscribe it to (phemacast:subscribe/1, release 0.3.5): entries a
# site agent publishes through the site's Retis Notify. Only a view that declares it is given them, as for live rows.
SUBSCRIBE = 'phemacast:subscribe'
SUBSCRIBE_DECLARATION = {'version': '1.0.0'}
# A view that joins calls through its container (docs/plans/forum-agent.md "Voice and video", V8): the media servers it
# may join, each a wss:// origin (or ws:// on this computer's own 127.0.0.1), and the media it may ask the person for. The
# container holds the call outside the view's frame and asks the person before any media turns on; the view hears only
# the call's state. Only a view whose reviewed manifest declares a server may join it.
CALLS = 'phemacast:calls'
# Keys a view takes from the browser while focus is in it (phemacast:keys): the frame stops the browser's own action for
# them, such as F5 reloading the whole Terminal tab, so a two-pane file manager can use F5 to copy. Only these may be
# taken; the keys that leave, close, quit, find or open the developer tools (F11, F12, Ctrl+W, Ctrl+T, Ctrl+L, Cmd+Q)
# always stay the browser's. A key with Shift is the same key (F6 takes Shift+F6 too).
KEYS = 'phemacast:keys'
VIEW_KEYS = ('F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'Tab', 'Space', 'Ctrl+Q')
CALL_MEDIA = ('microphone', 'camera', 'screen')
CALL_SERVER = re.compile(r'wss://[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?(?::[0-9]{1,5})?|ws://127\.0\.0\.1:[0-9]{1,5}')
AI_TITLE_LANGUAGES = ('zh-Hant','zh-Hans','ja','es','fr')
# A short first-open intro the view's owner writes: a few steps the Terminal shows once per account when the view first
# opens, and again from the window's How to Use (Alvin, 2026-12-08, gap 11). Each step's English title and text are
# keys of the view's `phemacast:ui` catalog, translated into every language of AI_TITLE_LANGUAGES. `id` names this
# version of the intro: a new id shows the changed intro once more to people who saw the old one.
INTRO = 'phemacast:intro'
# The plain words an operation's confirmation shows for its fields, on the operation's own binding.
REVIEW = 'phemacast:review'
INTRO_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$')
MAX_INTRO_STEPS = 6
LANGUAGE_TAG = re.compile(r'^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$')
PLACEHOLDER = re.compile(r'\{\d+\}')
# Control and bidirectional-override characters; the same set the host refuses in a view's title and status.
UNSAFE_TEXT = re.compile(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')
CREDENTIAL_NAME = re.compile(r'(api.?key|token|secret|password|passwd|credential|cookie|session)', re.I)
POINTER = re.compile(r'(?:/[A-Za-z0-9_~-]+)+')


def exact(value, required, optional=()):
    if not isinstance(value, dict) or set(value)-set(required)-set(optional) or not set(required)<=set(value):
        raise ValueError('Unexpected or missing contract fields.')


def bounded_schema(value):
    # Uses the same no-remote-reference and bounded-depth schema validation as registry.
    validate_definition({'id':'phemacast:agent-view-schema','version':'1.0.0',
        'description':'Generic view binding schema.', 'configurationSchema':{},
        'inputSchema':value, 'outputSchema':{}})
    return deepcopy(value)


def check(schema, value):
    if len(canonical(value).encode()) > 300_000: raise ValueError('Binding payload exceeds its limit.')
    Draft202012Validator(schema).validate(value)
    return deepcopy(value)


def origin(value, *, allow_local=False):
    parsed=urlsplit(value)
    if parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise ValueError('Use an exact credential-free origin.')
    if parsed.scheme not in ('https','http') or not parsed.hostname or parsed.port == 0:
        raise ValueError('Invalid owner origin.')
    try:local=ipaddress.ip_address(parsed.hostname).is_private or ipaddress.ip_address(parsed.hostname).is_loopback
    except ValueError:local=parsed.hostname=='localhost' or parsed.hostname.endswith('.local')
    if parsed.scheme!='https' and not (allow_local and local):raise ValueError('Owner views require HTTPS or explicitly paired local transport.')
    if local and not allow_local:raise ValueError('Local-network mounting requires separate approval.')
    return value


def manifest_digest(value):return digest(value)


def _property_names(node, depth=0):
    """Every property name a schema declares or requires, at any depth."""
    if depth>64:return
    if isinstance(node,dict):
        for key,item in node.items():
            if key in ('properties','patternProperties','dependentSchemas','dependentRequired') and isinstance(item,dict):yield from item
            if key=='required' and isinstance(item,list):yield from (name for name in item if isinstance(name,str))
            yield from _property_names(item,depth+1)
    elif isinstance(node,list):
        for item in node:yield from _property_names(item,depth+1)


def _plain_text(value, low, high, field):
    if not isinstance(value,str) or not low<=len(value)<=high or (low and not value.strip()) or UNSAFE_TEXT.search(value):
        raise ValueError(f'An AI action {field} is plain text of {low} to {high} characters.')


def validate_ai_actions(value):
    """Check `extensions['phemacast:ai-actions']`: the actions an AI app may ask the view to take.

    Declaring an action grants nothing. The container still checks each call against this list, its input schema and
    its effect, and never offers `delete` or `send` actions to AI apps.
    """
    if not isinstance(value,dict) or set(value)!={'version','actions'}:raise ValueError('AI actions need exactly a version and an action list.')
    if value['version']!='1.0.0':raise ValueError('Unsupported AI actions version.')
    actions=value['actions']
    if not isinstance(actions,list) or not 1<=len(actions)<=32:raise ValueError('Declare 1 to 32 AI actions.')
    seen=set()
    for action in actions:
        exact(action,['id','title','description','effect','inputSchema','maxPoints','confirm','sourceModes'],['outputSchema','idempotencyPointer'])
        if not isinstance(action['id'],str) or not AI_ACTION_ID.fullmatch(action['id']) or action['id'] in seen:
            raise ValueError('Each AI action needs a unique lower-case id.')
        seen.add(action['id'])
        _plain_text(action['title'],1,80,'title');_plain_text(action['description'],0,500,'description')
        if action['effect'] not in AI_ACTION_EFFECTS:raise ValueError('Declare the AI action effect.')
        schema=action['inputSchema']
        if not isinstance(schema,dict) or schema.get('type')!='object' or schema.get('additionalProperties') is not False:
            raise ValueError('An AI action input is a closed object schema.')
        bounded_schema(schema)
        if len(canonical(schema).encode())>32_000:raise ValueError('An AI action input schema exceeds 32 KB.')
        if any(CREDENTIAL_NAME.search(name) for name in _property_names(schema)):
            raise ValueError('AI action inputs never carry keys, tokens, passwords or other credentials.')
        if 'outputSchema' in action:
            if not isinstance(action['outputSchema'],dict):raise ValueError('An AI action output schema is a schema object.')
            bounded_schema(action['outputSchema'])
        points=action['maxPoints']
        if type(points) is not int or not 0<=points<=100_000:raise ValueError('AI action points are a whole number from 0 to 100000.')
        if action['effect'] in ('read','view') and points:raise ValueError('Read and view actions are free.')
        if 'idempotencyPointer' in action and (not isinstance(action['idempotencyPointer'],str) or not POINTER.fullmatch(action['idempotencyPointer'])):
            raise ValueError('Invalid AI action idempotency pointer.')
        if action['confirm'] not in ('auto','always'):raise ValueError('An AI action confirms auto or always.')
        modes=action['sourceModes']
        if (not isinstance(modes,list) or not modes or any(not isinstance(mode,str) for mode in modes)
                or len(set(modes))!=len(modes) or not set(modes)<={'parameters','snapshot'}):
            raise ValueError('Explicit AI action source modes required.')
        if 'snapshot' in modes and action['effect']!='read':raise ValueError('Only read actions may run on a snapshot.')
    return deepcopy(value)


def live_rows(manifest):
    """Whether a reviewed manifest asks for live rows (`phemacast:live-rows`); only such a view is given a live stream."""
    return (manifest.get('extensions') or {}).get(LIVE_ROWS) == LIVE_ROWS_DECLARATION


def live_rows_extension():
    """The manifest extension a view declares when its owner's answers name live rows."""
    return {LIVE_ROWS: dict(LIVE_ROWS_DECLARATION)}


def subscribes(manifest):
    """Whether a reviewed manifest takes subscribed entries (`phemacast:subscribe`); only such a view is given them."""
    return (manifest.get('extensions') or {}).get(SUBSCRIBE) == SUBSCRIBE_DECLARATION


def subscribe_extension():
    """The manifest extension a view declares when its owner's answers name subscriptions."""
    return {SUBSCRIBE: dict(SUBSCRIBE_DECLARATION)}


def validate_calls(value):
    """A `phemacast:calls` declaration: version 1.0.0, one to eight media servers, and the media, the microphone among them."""
    exact(value, ['version', 'servers', 'media'])
    servers, media = value['servers'], value['media']
    if value['version'] != '1.0.0':raise ValueError('Declare calls as version 1.0.0.')
    if (not isinstance(servers, list) or not 1 <= len(servers) <= 8 or len(set(map(str, servers))) != len(servers)
            or any(not isinstance(item, str) or not CALL_SERVER.fullmatch(item) for item in servers)):
        raise ValueError('Declare each media server as a wss:// origin, or ws://127.0.0.1 with its port.')
    if (not isinstance(media, list) or len(set(map(str, media))) != len(media)
            or any(item not in CALL_MEDIA for item in media) or 'microphone' not in media):
        raise ValueError('Declare the call media: the microphone, and the camera or screen if used.')
    return deepcopy(value)


def calls(manifest):
    """The calls a reviewed manifest declares (`phemacast:calls`), or None: only such a view may ask for one."""
    value = (manifest.get('extensions') or {}).get(CALLS)
    return validate_calls(value) if value is not None else None


def calls_extension(servers, media=('microphone',)):
    """The manifest extension a view declares to join calls on these media servers with these media."""
    return {CALLS: validate_calls({'version': '1.0.0', 'servers': list(servers), 'media': list(media)})}


def validate_keys(value):
    """A `phemacast:keys` declaration: version 1.0.0 and one or more keys from VIEW_KEYS, each once."""
    exact(value, ['version', 'keys'])
    keys = value['keys']
    if value['version'] != '1.0.0':
        raise ValueError('Declare keys as version 1.0.0.')
    if (not isinstance(keys, list) or not 1 <= len(keys) <= len(VIEW_KEYS) or len(set(map(str, keys))) != len(keys)
            or any(key not in VIEW_KEYS for key in keys)):
        raise ValueError('Declare the keys a view takes from: ' + ', '.join(VIEW_KEYS) + '.')
    return deepcopy(value)


def view_keys(manifest):
    """The keys a reviewed manifest takes (`phemacast:keys`), as a list; empty when it takes none."""
    value = (manifest.get('extensions') or {}).get(KEYS)
    return list(validate_keys(value)['keys']) if value is not None else []


def keys_extension(keys):
    """The manifest extension a view declares to take these keys from the browser."""
    return {KEYS: validate_keys({'version': '1.0.0', 'keys': list(keys)})}


def ai_actions(manifest):
    """The actions a validated manifest offers to AI apps, as a new list; empty when it offers none."""
    declared=(manifest.get('extensions') or {}).get(AI_ACTIONS)
    return deepcopy(declared['actions']) if declared else []


def validate_ai_action_marks(value, actions):
    """Check `extensions['phemacast:ai-action-marks']`: each marked action is one the view declares, with 1 to 8 words."""
    if not isinstance(value,dict) or set(value)!={'version','marks'} or value['version']!='1.0.0' or not isinstance(value['marks'],dict):
        raise ValueError('AI action marks are exactly a version 1.0.0 and its marks.')
    declared={action['id'] for action in actions}
    for action,words in value['marks'].items():
        if action not in declared:raise ValueError('Mark only an AI action the view declares: ' + repr(str(action)[:80]) + '.')
        if (not isinstance(words,list) or not 1<=len(words)<=8 or len(set(map(str,words)))!=len(words)
                or any(not isinstance(word,str) or not AI_MARK.fullmatch(word) for word in words)):
            raise ValueError('Mark an AI action with 1 to 8 different short words.')
    return deepcopy(value)


def ai_action_marks(manifest):
    """The words a validated manifest puts on its AI actions, {action id: [word, ...]}; empty when it marks none."""
    declared=(manifest.get('extensions') or {}).get(AI_ACTION_MARKS)
    return deepcopy(declared['marks']) if declared else {}


def validate_ui_catalog(value):
    """Check a `phemacast:ui` catalog: {version: 1, defaultLocale, messages: {text: {language: text}}}, the rules the
    Terminal's own catalog check applies (web/phema-i18n.js validateUIBundle)."""
    if not isinstance(value,dict) or set(value)!={'version','defaultLocale','messages'} or value['version']!=1:
        raise ValueError('A UI catalog has exactly a version 1, a default language and its messages.')
    if not isinstance(value['defaultLocale'],str) or not LANGUAGE_TAG.fullmatch(value['defaultLocale']):
        raise ValueError('A UI catalog names its default language.')
    messages=value['messages']
    if not isinstance(messages,dict) or len(messages)>1000:raise ValueError('A UI catalog has at most 1000 messages.')
    for key,translations in messages.items():
        if not isinstance(key,str) or not 1<=len(key)<=2000 or not isinstance(translations,dict) or len(translations)>20:
            raise ValueError('Invalid UI catalog message.')
        for language,text in translations.items():
            if (not isinstance(language,str) or not LANGUAGE_TAG.fullmatch(language) or not isinstance(text,str)
                    or not 1<=len(text)<=4000 or UNSAFE_TEXT.search(text)
                    or sorted(PLACEHOLDER.findall(text))!=sorted(PLACEHOLDER.findall(key))):
                raise ValueError('Invalid UI catalog translation of ' + repr(key[:80]) + '.')
    return deepcopy(value)


def ai_action_extensions(actions, titles):
    """The manifest extensions for a view's AI actions: the actions (`phemacast:ai-actions`) and the titles in each of
    the container's languages (`phemacast:ui`). `titles` maps each action's English title to {language: title}; a title
    missing a language is refused here, when the owner builds its release, so it never reaches a person in English."""
    actions=[deepcopy(dict(row)) for row in actions]
    if not actions:return {}
    missing=[f"{action['title']!r} ({', '.join(language for language in AI_TITLE_LANGUAGES if not (titles.get(action['title']) or {}).get(language))})"
             for action in actions if any(not (titles.get(action['title']) or {}).get(language) for language in AI_TITLE_LANGUAGES)]
    if missing:raise ValueError('Translate every AI action title: ' + '; '.join(missing[:10]))
    used={action['title'] for action in actions}
    catalog={'version':1,'defaultLocale':'en','messages':{title:{language:titles[title][language] for language in AI_TITLE_LANGUAGES}
                                                       for title in sorted(used)}}
    return {AI_ACTIONS:validate_ai_actions({'version':'1.0.0','actions':actions}),UI:validate_ui_catalog(catalog)}


def validate_review(value):
    """Check an operation's `extensions['phemacast:review']`: {root, labels: {field: words}, values: {field: {value:
    words}}}, the plain words its confirmation shows for the fields under `root`, a pointer into the input. Words only: a
    field without any still shows in the confirmation's full list, so they can never hide what is sent."""
    if not isinstance(value,dict) or not {'root','labels'}<=set(value)<={'root','labels','values'}:raise ValueError('A review has a root, its labels and, if any, its values.')
    if not isinstance(value['root'],str) or not re.fullmatch(r'(?:/[A-Za-z0-9_~-]+){0,16}',value['root']):raise ValueError('A review names where its fields start.')
    labels,values=value['labels'],value.get('values',{})
    if not isinstance(labels,dict) or not 1<=len(labels)<=64 or not isinstance(values,dict) or not set(values)<=set(labels):
        raise ValueError('A review labels 1 to 64 fields, and names values only of those.')
    for words in (labels,*values.values()):
        if not isinstance(words,dict) or len(words)>64:raise ValueError('A review names at most 64 values of a field.')
        for name,text in words.items():
            if not isinstance(name,str) or not 1<=len(name)<=128:raise ValueError('A review labels a field by its name.')
            _plain(text,1,80,'A review label')
    return deepcopy(value)


def validate_intro(value):
    """Check `extensions['phemacast:intro']`: {version: '1.0.0', id, steps: [{title, text}]}, 1 to 6 short steps in
    plain text. The intro is words only: no markup, links or actions, so showing it can never do anything."""
    if not isinstance(value,dict) or set(value)!={'version','id','steps'}:raise ValueError('An intro has exactly a version, an id and its steps.')
    if value['version']!='1.0.0':raise ValueError('Unsupported intro version.')
    if not isinstance(value['id'],str) or not INTRO_ID.fullmatch(value['id']):raise ValueError('Name the intro version with a short id.')
    steps=value['steps']
    if not isinstance(steps,list) or not 1<=len(steps)<=MAX_INTRO_STEPS:raise ValueError(f'An intro has 1 to {MAX_INTRO_STEPS} steps.')
    for step in steps:
        exact(step,['title','text'])
        _plain(step['title'],1,80,'An intro step title');_plain(step['text'],1,400,'An intro step text')
    return deepcopy(value)


def _plain(value, low, high, what):
    if not isinstance(value,str) or not low<=len(value)<=high or not value.strip() or UNSAFE_TEXT.search(value) or '<' in value:
        raise ValueError(f'{what} is plain text of {low} to {high} characters.')


def intro_extensions(steps, texts, intro_id='1'):
    """The manifest extensions for a view's first-open intro: the steps (`phemacast:intro`) and their words in each of the
    container's languages (`phemacast:ui`). `texts` maps each English title and text to {language: words}; a missing
    language is refused here, when the owner builds its release, as AI action titles are."""
    steps=[{'title':str(row['title']),'text':str(row['text'])} for row in steps]
    if not steps:return {}
    declared=validate_intro({'version':'1.0.0','id':intro_id,'steps':steps})
    used=[words for step in steps for words in (step['title'],step['text'])]
    missing=[f"{words[:40]!r} ({', '.join(language for language in AI_TITLE_LANGUAGES if not (texts.get(words) or {}).get(language))})"
             for words in used if any(not (texts.get(words) or {}).get(language) for language in AI_TITLE_LANGUAGES)]
    if missing:raise ValueError('Translate every intro step: ' + '; '.join(missing[:10]))
    catalog={'version':1,'defaultLocale':'en','messages':{words:{language:texts[words][language] for language in AI_TITLE_LANGUAGES}
                                                       for words in sorted(set(used))}}
    return {INTRO:declared,UI:validate_ui_catalog(catalog)}


def merge_ui(*extensions):
    """Several extension sets as one: their `phemacast:ui` catalogs joined, a text translated twice kept only when both
    say the same."""
    merged,messages={},{}
    for extension in extensions:
        for key,value in (extension or {}).items():
            if key!=UI:merged[key]=deepcopy(value);continue
            for words,translations in value['messages'].items():
                if words in messages and messages[words]!=translations:raise ValueError('Two translations of ' + repr(words[:80]) + '.')
                messages[words]=deepcopy(translations)
    if messages:merged[UI]=validate_ui_catalog({'version':1,'defaultLocale':'en','messages':dict(sorted(messages.items()))})
    return merged


def intro(manifest):
    """A validated manifest's intro with each step in every language it publishes: {id, steps: [{title, text,
    translations: {language: {title, text}}}]}; None for a view that publishes none."""
    declared=(manifest.get('extensions') or {}).get(INTRO)
    if not declared:return None
    messages=((manifest.get('extensions') or {}).get(UI) or {}).get('messages') or {}
    steps=[]
    for step in declared['steps']:
        titles,texts=messages.get(step['title']) or {},messages.get(step['text']) or {}
        steps.append({'title':step['title'],'text':step['text'],
                      'translations':{language:{'title':titles.get(language,step['title']),'text':texts.get(language,step['text'])}
                                      for language in sorted(set(titles)|set(texts))}})
    return {'id':declared['id'],'steps':steps}


def ai_action_titles(manifest):
    """{action id: {language: title}} for a validated manifest's AI actions, from its `phemacast:ui` catalog; empty for
    a view that publishes none (an older release: its titles stay in English)."""
    messages=((manifest.get('extensions') or {}).get(UI) or {}).get('messages') or {}
    return {action['id']:dict(messages[action['title']]) for action in ai_actions(manifest)
            if isinstance(messages.get(action['title']),dict)}


def validate_manifest(value, *, allow_local=False):
    exact(value,['schema','version','publisher','viewId','release','origin','assets','html',
        'parameterSchema','operations','dependencies','requirements','disclosure'],['extensions'])
    if value['schema']!=MANIFEST or value['version']!='1.0.0':raise ValueError('Unsupported view manifest version.')
    exact(value['publisher'],['agentId','implementationDigest'])
    if not ID.fullmatch(str(value['viewId'])) or not HASH.fullmatch(str(value['release'])):raise ValueError('Invalid immutable view release.')
    if not HASH.fullmatch(str(value['publisher']['implementationDigest'])) or not 1<=len(str(value['publisher']['agentId']))<=200:
        raise ValueError('Publisher identity/build digest required.')
    origin(value['origin'],allow_local=allow_local)
    exact(value['assets'],['script'],['style'])
    for item in value['assets'].values():
        exact(item,['path','digest','bytes'])
        if not LOCAL.fullmatch(str(item['path'])) or '..' in item['path'] or item['path'].startswith('//'):
            raise ValueError('Assets must use pinned owner-relative paths.')
        if not HASH.fullmatch(str(item['digest'])) or type(item['bytes']) is not int or not 0<item['bytes']<=1_000_000:
            raise ValueError('Bounded immutable asset digest required.')
    if not isinstance(value['html'],str) or len(value['html'].encode())>100_000:raise ValueError('Bounded mount markup required.')
    if re.search(r'<\s*(script|iframe|object|embed|base|link|meta)\b|\s(on\w+|src|href|action|srcdoc)\s*=',value['html'],re.I):
        raise ValueError('Mount markup cannot contain executable or network elements.')
    bounded_schema(value['parameterSchema'])
    if not isinstance(value['operations'],list) or len(value['operations'])>128:raise ValueError('Too many operation bindings.')
    seen=set()
    for item in value['operations']:
        exact(item,['id','ref','classification','delivery','sourceModes'],['revisionPointer','idempotencyPointer','extensions'])
        if not ID.fullmatch(str(item['id'])) or item['id'] in seen:raise ValueError('Unique operation binding ID required.')
        seen.add(item['id']);validate_ref(item['ref'])
        if item['classification'] not in ('public','private','confidential'):raise ValueError('Declare data classification.')
        if REVIEW in (item.get('extensions') or {}):validate_review(item['extensions'][REVIEW])
        if not isinstance(item['delivery'],list) or not item['delivery'] or not set(item['delivery'])<={'request','job','stream','snapshot','status'}:raise ValueError('Invalid operation delivery.')
        if not isinstance(item['sourceModes'],list) or not item['sourceModes'] or not set(item['sourceModes'])<={'parameters','snapshot'}:raise ValueError('Explicit source modes required.')
        if 'snapshot' in item['sourceModes'] and not set(item['delivery'])<={'snapshot'}:raise ValueError('Snapshot bindings may only read saved snapshots.')
        for key in ('revisionPointer','idempotencyPointer'):
            if key in item and (not isinstance(item[key],str) or not re.fullmatch(r'(?:/[A-Za-z0-9_~-]+)+',item[key])):raise ValueError('Invalid control binding pointer.')
    if not isinstance(value['dependencies'],list) or len(value['dependencies'])>32:raise ValueError('Too many onward dependencies.')
    for dep in value['dependencies']:
        exact(dep,['agentId','operation','ref','maxCalls','fields'])
        validate_ref(dep['ref'])
        if not 1<=len(str(dep['agentId']))<=200 or not ID.fullmatch(str(dep['operation'])) or type(dep['maxCalls']) is not int or not 1<=dep['maxCalls']<=32:raise ValueError('Bound dependency authority.')
        if not isinstance(dep['fields'],list) or len(dep['fields'])>64 or any(not isinstance(f,str) or len(f)>128 for f in dep['fields']):raise ValueError('Declare bounded data flow fields.')
    for requirement in value['requirements']:validate_requirement(requirement)
    exact(value['disclosure'],['codeExecution','privateData','localNetwork','confidentialRequiresEgressGuard'])
    if any(type(v) is not bool for v in value['disclosure'].values()) or not value['disclosure']['codeExecution'] or not value['disclosure']['confidentialRequiresEgressGuard']:
        raise ValueError('Explicit code/disclosure review required; confidential egress guard cannot be disabled.')
    if any(o['classification'] in ('private','confidential') for o in value['operations']) and not value['disclosure']['privateData']:
        raise ValueError('Private bindings require a separate private-data disclosure.')
    extensions=value.get('extensions',{})
    if not isinstance(extensions,dict) or len(extensions)>64 or any(not re.fullmatch(r'[a-z][a-z0-9.-]+:[A-Za-z0-9._-]+',k) for k in extensions):raise ValueError('Use namespaced extensions.')
    if AI_ACTIONS in extensions:validate_ai_actions(extensions[AI_ACTIONS])
    if AI_ACTION_MARKS in extensions:validate_ai_action_marks(extensions[AI_ACTION_MARKS],ai_actions(value))
    if UI in extensions:validate_ui_catalog(extensions[UI])
    if LIVE_ROWS in extensions and extensions[LIVE_ROWS]!=LIVE_ROWS_DECLARATION:raise ValueError('Declare live rows as {"version": "1.0.0"}.')
    if SUBSCRIBE in extensions and extensions[SUBSCRIBE]!=SUBSCRIBE_DECLARATION:raise ValueError('Declare subscribed entries as {"version": "1.0.0"}.')
    if CALLS in extensions:validate_calls(extensions[CALLS])
    if KEYS in extensions:validate_keys(extensions[KEYS])
    if INTRO in extensions:validate_intro(extensions[INTRO])
    if len(canonical(value).encode())>512_000:raise ValueError('Manifest too large.')
    return deepcopy(value)


def verify_assets(manifest, assets):
    if set(assets)!=set(manifest['assets']):raise ValueError('Release asset set mismatch.')
    for name, descriptor in manifest['assets'].items():
        data=assets[name]
        if len(data)!=descriptor['bytes'] or hashlib.sha256(data).hexdigest()!=descriptor['digest']:
            raise ValueError('Release asset integrity mismatch.')
    return {name:data.decode('utf-8') for name,data in assets.items()}


def resolve_contracts(manifest, resolver):
    """Resolver must check exact ref, current publisher ownership and audience.

    Its implementation is an authenticated registry/paired-owner adapter, never
    metadata supplied by the mounted UI. Test evidence does not grant invocation.
    """
    contracts={}
    for item in manifest['operations']:
        resolved=resolver(item['ref'])
        if resolved['ref']!=item['ref']:raise PermissionError('Contract digest mismatch.')
        resource=validate_operation(resolved['resource'])
        if resource['publisher']!=manifest['publisher']:raise PermissionError('Operation publisher/build mismatch.')
        if resolved.get('verification')!='tested':raise PermissionError('Reviewed contract evidence required for active UI.')
        if ('{' in resource['transport']['path'] or '}' in resource['transport']['path']) and resource.get('inputBinding','body')!='http-envelope':
            raise PermissionError('Parameterized operation needs explicit http-envelope input binding.')
        if resource['constraints']['expectedRevision'] and 'revisionPointer' not in item:
            raise PermissionError('Revision-required operations need a grant-bound input pointer.')
        if resource['constraints']['idempotency']=='required' and 'idempotencyPointer' not in item:
            raise PermissionError('Effect operations need a grant-bound idempotency input pointer.')
        if 'snapshot' in item['sourceModes'] and any(resource['effects'].values()):raise PermissionError('Snapshot operation cannot have effects.')
        selected=item.get('extensions',{}).get('phemacast:dependencies')
        if selected is not None:
            if not isinstance(selected,list) or len(selected)>32 or len({canonical(ref) for ref in selected})!=len(selected):raise PermissionError('Bound unique selected dependencies.')
            if selected!=resource['downstream']:raise PermissionError('View binding must disclose every declared operation dependency.')
            if any(ref not in [dep['ref'] for dep in manifest['dependencies']] for ref in selected):raise PermissionError('Operation dependency is absent from the reviewed view.')
        bounded_schema(resource['inputSchema']);bounded_schema(resource['outputSchema'])
        contracts[item['id']]=resource
    for dep in manifest['dependencies']:
        resolved=resolver(dep['ref']);resource=validate_operation(resolved['resource'])
        if resolved['ref']!=dep['ref'] or resource['publisher']['agentId']!=dep['agentId'] or resource['operation']!=dep['operation'] or resolved.get('verification')!='tested':
            raise PermissionError('Onward dependency does not match reviewed publisher/operation.')
    return contracts


def refresh_binding(manifest,entry,known,resolver):
    """Fresh selected-resource admission; immutable schemas were checked at mount.

    Do not validate or remotely resolve every unrelated binding on each click.
    The exact selected resource must still have current audience/owner/evidence
    from the trusted resolver, and must equal the initially validated content.
    Onward resources are independently rechecked by the verified grant backend.
    """
    resolved=resolver(entry['ref'])
    if (resolved.get('ref')!=entry['ref'] or resolved.get('verification')!='tested'
            or resolved.get('resource')!=known or known['publisher']!=manifest['publisher']):
        raise PermissionError('Current immutable operation admission changed.')
    return known
