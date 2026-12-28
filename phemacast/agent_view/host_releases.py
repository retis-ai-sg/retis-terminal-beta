"""Approved immutable generic hosts, selected independently for each new mount.

Only the local deployment configuration selects code. Phemas and publishers
cannot add a host, runtime, URL, or filesystem path to this registry.
"""
import hashlib,json,os,re,subprocess,tempfile
from pathlib import Path
from prompits.core.capabilities import digest
from .confined_guard import ConfinedRuntime

SCHEMA='phemacast:agent-view-host-release/1'
REFERENCE='phemacast:agent-view-host-release-ref/1'
# Requested by the host's operation feedback relative to host.mjs.
STYLE='owner-busy.css'
# The media client the host loads only when a view joins a call (candidate/call.mjs): third-party code, so it is its own
# file, built only from the packages the agent-view tools pin, with their notices beside it. Its digest and size are
# built into host.mjs, which checks them before importing it.
CALL_CLIENT='call-client.mjs'
CALL_NOTICES='call-client-notices.txt'
# The packages it may carry: LiveKit's ESM file already holds its own dependencies, so the notices cover the whole tree
# its package.json files name (type-only @types packages aside), and nothing outside this list may appear in it.
CALL_PACKAGES=frozenset({'livekit-client','@livekit/protocol','@livekit/mutex','@bufbuild/protobuf','events','jose','loglevel',
    'machina','sdp','sdp-transform','tslib','typed-emitter','webrtc-adapter'})

# A call's background and noise effects (candidate/call-effects.mjs, docs/plans/forum-call-effects.md): loaded only when
# the person turns one on, so their own module, built only from these pinned packages, beside the files they read (each
# named in the module and the manifest by size and SHA-256) and their notices.
CALL_EFFECTS='call-effects.mjs'
EFFECTS_NOTICES='call-effects-notices.txt'
EFFECTS_FOLDER='call-effects'
EFFECT_PACKAGES=frozenset({'@livekit/track-processors','@mediapipe/tasks-vision','@sapphi-red/web-noise-suppressor'})
# Served name: (package, file in it). Only MediaPipe's SIMD build is carried; a page without SIMD gets no background.
EFFECT_PACKAGE_FILES={'vision_wasm_internal.js':('@mediapipe/tasks-vision','wasm/vision_wasm_internal.js'),
    'vision_wasm_internal.wasm':('@mediapipe/tasks-vision','wasm/vision_wasm_internal.wasm'),
    'rnnoise-worklet.js':('@sapphi-red/web-noise-suppressor','dist/rnnoise/workletProcessor.js'),
    'rnnoise.wasm':('@sapphi-red/web-noise-suppressor','dist/rnnoise.wasm'),
    'rnnoise_simd.wasm':('@sapphi-red/web-noise-suppressor','dist/rnnoise_simd.wasm')}
# The selfie segmenter, kept in this repository (models/README.md), copied only while it is this file.
SEGMENTER=('selfie_segmenter.tflite','191ac9529ae506ee0beefa6b2c945a172dab9d07d1e802a290a4e4038226658b',249537)
EFFECT_FILE_LIMIT=16000000
EFFECT_NAME=re.compile(r'[a-z0-9][a-z0-9_.-]{0,63}')

def esbuild_program(dependencies,*,windows=os.name=='nt'):
    # On Windows node_modules/.bin/esbuild is a shell script; npm puts the platform's own esbuild.exe beside it.
    modules=Path(dependencies)/'node_modules'
    found=sorted(modules.glob('@esbuild/win32-*/esbuild.exe')) if windows else []
    return str(found[0] if found else modules/'.bin/esbuild')

def package_of(path,modules):
    """The npm package (name, folder) a bundled file came from, or None when it is outside node_modules."""
    try:parts=Path(path).resolve().relative_to(modules).parts
    except ValueError:return None
    name='/'.join(parts[:2]) if parts and parts[0].startswith('@') else (parts[0] if parts else '')
    return (name,modules/name) if name and '..' not in parts else None

def call_client_notices(packages,title='The Terminal\'s call client'):
    """Each bundled package's name, version, licence and licence texts, as the call client's third-party notices."""
    sections=[title+' includes the following third-party software, unmodified, under their own licenses.\n']
    for name,folder in sorted(packages.items()):
        meta=json.loads((folder/'package.json').read_text(encoding='utf-8'))
        sections.append('='*78+'\n'+name+' '+str(meta.get('version',''))+' — '+str(meta.get('license',''))+'\n'+str(meta.get('homepage') or '')+'\n')
        texts=sorted(p for p in folder.iterdir() if p.is_file() and re.match(r'(?i)(licen[cs]e|copying|notice)',p.name))
        for text in texts:
            sections.append('--- '+text.name+' ---\n'+text.read_text(encoding='utf-8',errors='replace').strip()+'\n')
        # A package that ships no licence file (@bufbuild/protobuf): the copyright and licence headers of its own files.
        if not texts:
            headers=[]
            for code in sorted(folder.rglob('*.js')):
                found=re.match(r'((?://[^\n]*\n)+)',code.read_text(encoding='utf-8',errors='replace'))
                lines=[line[2:].strip() for line in found.group(1).splitlines()] if found else []
                if not lines or not lines[0].startswith('Copyright'):continue
                end=next((i for i,line in enumerate(lines) if line.endswith(('limitations under the License.','POSSIBILITY OF SUCH DAMAGE.'))),len(lines)-1)
                header='\n'.join(lines[:end+1])
                if header not in headers:headers.append(header)
            # Nor those (@mediapipe/tasks-vision, whose code is minified): the licence header of its type declarations.
            for code in sorted(folder.glob('*.d.ts')) if not headers else []:
                found=re.match(r'/\*\*?\s*\n((?:\s*\*[^\n]*\n)+?)\s*\*/',code.read_text(encoding='utf-8',errors='replace'))
                lines=[line.strip().lstrip('*').strip() for line in found.group(1).splitlines()] if found else []
                header='\n'.join(lines).strip()
                if header.startswith('Copyright') and header not in headers:headers.append(header)
            if not headers:raise ValueError('The call client bundles a package with no licence text: '+name)
            sections+=['--- header of its files ---\n'+header+'\n' for header in headers]
    return '\n'.join(sections).encode()

def build_call_client(esbuild,root,dependencies,temporary):
    """call-client.mjs from the pinned packages only, and its notices; None when the tools pin no call client."""
    modules=(Path(dependencies)/'node_modules').resolve()
    if not (modules/'livekit-client/package.json').is_file():return None
    output=Path(temporary)/CALL_CLIENT;meta=Path(temporary)/(CALL_CLIENT+'.json')
    subprocess.run([esbuild,str(root/'phemacast/agent_view/candidate/call-client.mjs'),'--bundle','--format=esm','--minify','--legal-comments=none',
        '--outfile='+str(output),'--metafile='+str(meta)],cwd=root,check=True,capture_output=True,env={**os.environ,'NODE_PATH':str(modules)})
    inputs=[(root/path).resolve() for path in json.loads(meta.read_text(encoding='utf-8'))['inputs']];packages={};own=[]
    for path in inputs:
        found=package_of(path,modules)
        if found is None:own.append(path);continue
        if found[0] not in CALL_PACKAGES:raise ValueError('The call client may bundle only its pinned packages: '+found[0])
        packages[found[0]]=found[1]
    if any(not p.is_relative_to(root/'phemacast') for p in own):raise ValueError('A generic host cannot bundle application code.')
    todo=list(packages)
    while todo:
        for name in json.loads((packages[todo.pop()]/'package.json').read_text(encoding='utf-8')).get('dependencies') or {}:
            if name.startswith('@types/') or name in packages:continue
            if name not in CALL_PACKAGES or not (modules/name/'package.json').is_file():raise ValueError('The call client may bundle only its pinned packages: '+name)
            packages[name]=modules/name;todo.append(name)
    rows=[{'name':name,'version':json.loads((folder/'package.json').read_text(encoding='utf-8')).get('version'),
           'license':json.loads((folder/'package.json').read_text(encoding='utf-8')).get('license')} for name,folder in sorted(packages.items())]
    return output.read_bytes(),call_client_notices(packages),own,rows

def build_call_effects(esbuild,root,dependencies,temporary):
    """call-effects.mjs from its pinned packages only, the files it reads, and their notices; None when the tools pin none."""
    modules=(Path(dependencies)/'node_modules').resolve()
    if not all((modules/name/'package.json').is_file() for name in EFFECT_PACKAGES):return None
    files={}
    for served,(name,inside) in sorted(EFFECT_PACKAGE_FILES.items()):
        data=(modules/name/inside).read_bytes()
        # The worklet's source map is not carried, so its last line, naming one, is dropped.
        if served.endswith('.js'):data=re.sub(rb'\n//# sourceMappingURL=[^\n]*\s*$',b'\n',data)
        files[served]=data
    model=(root/'phemacast/agent_view/models'/SEGMENTER[0]).read_bytes()
    if len(model)!=SEGMENTER[2] or hashlib.sha256(model).hexdigest()!=SEGMENTER[1]:raise ValueError('The selfie segmenter is not the approved file.')
    files[SEGMENTER[0]]=model
    for picture in sorted((root/'phemacast/agent_view/candidate/backgrounds').glob('*.svg')):files['bg-'+picture.name]=picture.read_bytes()
    if any(not EFFECT_NAME.fullmatch(name) or not 1<=len(data)<=EFFECT_FILE_LIMIT for name,data in files.items()):raise ValueError('An effect file is unnamed or too large.')
    entries={name:{'digest':hashlib.sha256(data).hexdigest(),'bytes':len(data)} for name,data in sorted(files.items())}
    output=Path(temporary)/CALL_EFFECTS;meta=Path(temporary)/(CALL_EFFECTS+'.json')
    # track-processors takes only a logger from livekit-client: call-effects-log.mjs stands in, so no second call client.
    subprocess.run([esbuild,str(root/'phemacast/agent_view/candidate/call-effects.mjs'),'--bundle','--format=esm','--minify','--legal-comments=none',
        '--alias:livekit-client='+str(root/'phemacast/agent_view/candidate/call-effects-log.mjs'),
        '--define:PHEMACAST_EFFECT_FILES='+json.dumps(entries,sort_keys=True),'--outfile='+str(output),'--metafile='+str(meta)],
        cwd=root,check=True,capture_output=True,env={**os.environ,'NODE_PATH':str(modules)})
    inputs=[(root/path).resolve() for path in json.loads(meta.read_text(encoding='utf-8'))['inputs'] if path!='<define:PHEMACAST_EFFECT_FILES>']
    packages={};own=[]
    for path in inputs:
        found=package_of(path,modules)
        if found is None:own.append(path);continue
        if found[0] not in EFFECT_PACKAGES:raise ValueError('The call effects may bundle only their pinned packages: '+found[0])
        packages[found[0]]=found[1]
    if any(not p.is_relative_to(root/'phemacast') for p in own):raise ValueError('A generic host cannot bundle application code.')
    # The files come from these packages too, so their notices name every one, whether esbuild read it or not.
    packages.update({name:modules/name for name in EFFECT_PACKAGES})
    for folder in list(packages.values()):
        for name in json.loads((folder/'package.json').read_text(encoding='utf-8')).get('dependencies') or {}:
            if not name.startswith('@types/') and name not in packages:raise ValueError('The call effects may bundle only their pinned packages: '+name)
    rows=[{'name':name,'version':json.loads((folder/'package.json').read_text(encoding='utf-8')).get('version'),
           'license':json.loads((folder/'package.json').read_text(encoding='utf-8')).get('license')} for name,folder in sorted(packages.items())]
    notices=call_client_notices(packages,'The call\'s background and noise effects')+b'\n'+(root/'phemacast/agent_view/models/NOTICES.txt').read_bytes()
    return output.read_bytes(),notices,own+[root/'phemacast/agent_view/models/NOTICES.txt'],rows,files

def capture(*,source_root,dependencies,runtime_directory,destination):
    root=Path(source_root).resolve();destination=Path(destination).resolve()
    if destination.is_relative_to(root):raise ValueError('Keep captured host releases outside the source checkout.')
    runtime=ConfinedRuntime(runtime_directory)
    if runtime.directory.is_relative_to(root):raise ValueError('Keep the captured runtime outside the source checkout.')
    source=root/'phemacast/agent_view/candidate'
    destination.mkdir(parents=True,exist_ok=True,mode=0o700)
    # The single ESM file has no subsequent imports or application adapters.
    # Its operation feedback links owner-busy.css next to host.mjs, so the
    # release carries that stylesheet with its @import already inlined.
    with tempfile.TemporaryDirectory(dir=destination,prefix='.host-build-') as temporary:
        esbuild=esbuild_program(dependencies);inputs=[];built={}
        client=build_call_client(esbuild,root,dependencies,temporary)
        if client:built[CALL_CLIENT],built[CALL_NOTICES]=client[0],client[1];inputs+=client[2]
        effects=build_call_effects(esbuild,root,dependencies,temporary)
        if effects:built[CALL_EFFECTS],built[EFFECTS_NOTICES]=effects[0],effects[1];inputs+=effects[2]
        # host.mjs checks the call client's digest and size before it imports it (renderer.callClientLoader), and the
        # effects' the same way (renderer.callEffects).
        define=['--define:PHEMACAST_CALL_CLIENT='+json.dumps({'digest':hashlib.sha256(client[0]).hexdigest(),'bytes':len(client[0])})] if client else []
        define+=['--define:PHEMACAST_CALL_EFFECTS='+json.dumps({'digest':hashlib.sha256(effects[0]).hexdigest(),'bytes':len(effects[0])})] if effects else []
        for name,entry,flags in [('host.mjs',source/'renderer.mjs',['--format=esm',*define]),(STYLE,root/'phemacast/operation_forms_candidate/owner-busy.css',[])]:
            output=Path(temporary)/name;meta=Path(temporary)/(name+'.json')
            subprocess.run([esbuild,str(entry),'--bundle',*flags,'--minify','--outfile='+str(output),'--metafile='+str(meta)],cwd=root,check=True,capture_output=True)
            # esbuild lists an object-valued define as a virtual input; only the call client's own is expected.
            built[name]=output.read_bytes();inputs+=[(root/path).resolve() for path in json.loads(meta.read_text(encoding='utf-8'))['inputs'] if path not in ('<define:PHEMACAST_CALL_CLIENT>','<define:PHEMACAST_CALL_EFFECTS>')]
        if any(not any(p.is_relative_to(root/layer) for layer in ('phemacast','prompits')) for p in inputs):raise ValueError('A generic host cannot bundle application code.')
        # Named with '/' on every system, so a build on Windows names its release as the downloaded app does.
        hashes={p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    code=built['host.mjs']
    material={'schema':SCHEMA,'version':'1.0.0','module':{'file':'host.mjs','digest':hashlib.sha256(code).hexdigest(),'bytes':len(code)},
        'styles':{STYLE:{'digest':hashlib.sha256(built[STYLE]).hexdigest(),'bytes':len(built[STYLE])}},
        'runtime':{'digest':runtime.digest},'sourceHashes':hashes,
        **({'callClient':{'file':CALL_CLIENT,'digest':hashlib.sha256(built[CALL_CLIENT]).hexdigest(),'bytes':len(built[CALL_CLIENT]),
            'packages':client[3],'notices':{'file':CALL_NOTICES,'digest':hashlib.sha256(built[CALL_NOTICES]).hexdigest(),'bytes':len(built[CALL_NOTICES])}}} if client else {}),
        **({'callEffects':{'file':CALL_EFFECTS,'digest':hashlib.sha256(built[CALL_EFFECTS]).hexdigest(),'bytes':len(built[CALL_EFFECTS]),'packages':effects[3],
            'notices':{'file':EFFECTS_NOTICES,'digest':hashlib.sha256(built[EFFECTS_NOTICES]).hexdigest(),'bytes':len(built[EFFECTS_NOTICES])},
            'folder':EFFECTS_FOLDER,'files':{name:{'digest':hashlib.sha256(data).hexdigest(),'bytes':len(data)} for name,data in sorted(effects[4].items())}}} if effects else {})}
    identity=digest(material);manifest={**material,'release':identity}
    directory=destination/identity;directory.mkdir(exist_ok=True,mode=0o700)
    # The effects' files sit in a folder of their own, the address the effects read them from.
    if effects:(directory/EFFECTS_FOLDER).mkdir(exist_ok=True,mode=0o700)
    carried={**built,**({EFFECTS_FOLDER+'/'+name:data for name,data in effects[4].items()} if effects else {})}
    for name,data in {**carried,'manifest.json':json.dumps(manifest,sort_keys=True,indent=2).encode()}.items():
        path=directory/name
        if path.exists() and path.read_bytes()!=data:raise ValueError('Immutable host release collision.')
        if not path.exists():
            with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o400),'wb') as stream:stream.write(data)
    return {'release':identity,'directory':str(directory),'runtimeDirectory':str(runtime.directory)}

class HostReleases:
    def __init__(self,config_path):
        self.config_path=Path(config_path)
        config=self.configuration()
        # Existing unversioned clients continue using this exact runtime.
        self.legacy=ConfinedRuntime(config['runtime_directory'])
        self.runtimes={self.legacy.digest:self.legacy}

    def configuration(self):
        text=self.config_path.read_text(encoding='utf-8')
        if len(text)>512000:raise ValueError('Host configuration exceeds its limit.')
        return json.loads(text)

    def entries(self):
        value=self.configuration().get('host_releases',{})
        if not isinstance(value,dict):raise ValueError('Invalid approved host release registry.')
        rows=value.get('releases',[])
        if not isinstance(rows,list) or len(rows)>64:raise ValueError('Invalid approved host release list.')
        for row in rows:
            if not isinstance(row,dict) or set(row)!={'release','directory','runtimeDirectory'} or not isinstance(row['release'],str) or not re.fullmatch('[a-f0-9]{64}',row['release']):raise ValueError('Invalid approved host release registration.')
            if any(not isinstance(row[key],str) or not Path(row[key]).is_absolute() for key in ('directory','runtimeDirectory')):raise ValueError('Approved host paths must be absolute.')
        ids=[row.get('release') for row in rows]
        if len(ids)!=len(set(ids)):raise ValueError('Approved host releases have duplicate identities.')
        return value.get('default'),rows

    def load(self,identity=None):
        default,rows=self.entries();identity=identity or default
        row=next((r for r in rows if r.get('release')==identity),None)
        if row is None:raise PermissionError('This generic host release has not been approved.')
        directory=Path(row['directory'])
        if not directory.is_absolute():raise ValueError('Approved host release path must be absolute.')
        raw=(directory/'manifest.json').read_bytes()
        if len(raw)>128000:raise ValueError('Host manifest exceeds its limit.')
        manifest=json.loads(raw);material={k:v for k,v in manifest.items() if k!='release'}
        if manifest.get('schema')!=SCHEMA or manifest.get('version')!='1.0.0' or manifest.get('release')!=identity or digest(material)!=identity:
            raise PermissionError('Approved host manifest changed.')
        module=manifest['module']
        if module.get('file')!='host.mjs' or not 1<=module.get('bytes',0)<=1000000:raise ValueError('Invalid host module.')
        code=(directory/'host.mjs').read_bytes()
        if len(code)!=module['bytes'] or hashlib.sha256(code).hexdigest()!=module['digest']:
            raise PermissionError('Approved host code changed.')
        runtime=ConfinedRuntime(row['runtimeDirectory'])
        if runtime.digest!=manifest['runtime']['digest']:raise PermissionError('Host runtime differs from its approved release.')
        existing=self.runtimes.get(runtime.digest)
        if existing and existing.path!=runtime.path:
            # Identical captures may be stored at different deployment paths.
            existing.verify();runtime=existing
        self.runtimes[runtime.digest]=runtime
        return manifest,directory,runtime

    def reference(self):
        manifest,_,_=self.load()
        return {'schema':REFERENCE,'release':manifest['release'],
            'entrypoint':{'path':'/api/agent-view-host-releases/'+manifest['release']+'/host.mjs',
                'digest':manifest['module']['digest'],'bytes':manifest['module']['bytes']},
            'runtime':manifest['runtime']}

    def module(self,identity):
        manifest,directory,_=self.load(identity)
        code=(directory/'host.mjs').read_bytes()
        if len(code)!=manifest['module']['bytes'] or hashlib.sha256(code).hexdigest()!=manifest['module']['digest']:
            raise PermissionError('Approved host code changed.')
        return code

    def call_client(self,identity,name=CALL_CLIENT):
        """The release's call client or its notices, checked against its manifest; KeyError when it carries none."""
        manifest,directory,_=self.load(identity)
        entry=manifest.get('callClient')
        if not isinstance(entry,dict):raise KeyError('This host release carries no call client.')
        entry=entry if name==CALL_CLIENT else entry.get('notices') if name==CALL_NOTICES else None
        if not isinstance(entry,dict) or entry.get('file')!=name or not 1<=entry.get('bytes',0)<=2000000:raise KeyError('No such call client file.')
        data=(directory/name).read_bytes()
        if len(data)!=entry['bytes'] or hashlib.sha256(data).hexdigest()!=entry['digest']:raise PermissionError('Approved call client changed.')
        return data

    def call_effects(self,identity,name):
        """One of the release's call-effect files (the module, its notices, or a file it reads), checked against the
        manifest; KeyError when the release carries no such file."""
        manifest,directory,_=self.load(identity)
        entry=manifest.get('callEffects')
        if not isinstance(entry,dict) or not isinstance(name,str) or not EFFECT_NAME.fullmatch(name):raise KeyError('This host release carries no such call effect file.')
        if name==CALL_EFFECTS:found,path=entry,directory/CALL_EFFECTS
        elif name==EFFECTS_NOTICES:found,path=entry.get('notices'),directory/EFFECTS_NOTICES
        else:found,path=(entry.get('files') or {}).get(name),directory/EFFECTS_FOLDER/name
        if not isinstance(found,dict) or (name in (CALL_EFFECTS,EFFECTS_NOTICES) and found.get('file')!=name) or not 1<=found.get('bytes',0)<=EFFECT_FILE_LIMIT:
            raise KeyError('This host release carries no such call effect file.')
        data=path.read_bytes()
        if len(data)!=found['bytes'] or hashlib.sha256(data).hexdigest()!=found['digest']:raise PermissionError('Approved call effects changed.')
        return data

    def style(self,identity,name):
        manifest,directory,_=self.load(identity)
        # Releases captured before styles were carried declare none.
        entry=manifest.get('styles',{}).get(name)
        if not isinstance(entry,dict):raise KeyError('This host release declares no such style.')
        data=(directory/name).read_bytes()
        if len(data)!=entry.get('bytes') or hashlib.sha256(data).hexdigest()!=entry.get('digest'):
            raise PermissionError('Approved host style changed.')
        return data

    def runtime(self,host_release=None):
        if host_release:return self.load(host_release)[2]
        self.legacy.verify();return self.legacy

    def runtime_by_digest(self,identity):
        if not re.fullmatch('[a-f0-9]{64}',identity):raise PermissionError('Invalid runtime identity.')
        # An already mounted view retains its original guard and runtime even
        # when the default changes. No global remount or reload is performed.
        if identity in self.runtimes:
            runtime=self.runtimes[identity];runtime.verify();return runtime
        _,rows=self.entries()
        for row in rows:
            _,_,runtime=self.load(row['release'])
            if runtime.digest==identity:return runtime
        raise PermissionError('Runtime has not been admitted by an approved host release.')
