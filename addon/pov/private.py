"""Keeps players' names, SteamIDs and the demo's file name out of a scene. blank(folder) rewrites the working copy of a recording before it is
imported and returns what was taken out; Check(those).left() then searches the finished scene for it. Nothing here prints a name."""
import ast,functools,itertools,json,os,re,struct
ID=re.compile(r'7656119\d{10}')
SAID=('tool','status','map','sceneData','cameraSource')    # the manifest's texts the importer reads; any other, such as its notes, could hold a name
def cut_paths():
    """The importer keeps the sky's whole path in the scene, this computer's folders and all: only the file's name stays."""
    import bpy
    for s in bpy.data.scenes:
        if s.get('mvm_sky_file'): s['mvm_sky_file']=os.path.basename(s['mvm_sky_file'].replace('\\','/'))
class StillNamed(Exception):
    """A name or ID is left in the scene. Says in what kinds of places, never which."""
def found_in(folder):
    """What must not reach the scene: {original: stand-in}."""
    N={}; who=[]
    for l in open(os.path.join(folder,'scene.jsonl'),encoding='utf8'):
        r=json.loads(l)
        if r.get('viewedSteamId'): N.setdefault(str(r['viewedSteamId']),'0')
        for e in r.get('entities',[]):
            if e.get('label'): e['label'] in who or who.append(e['label'])
    free=(f'Player {i}' for i in itertools.count(1)); N.update((k,next(x for x in free if x not in who)) for k in who); p=os.path.join(folder,'manifest.json')
    if os.path.exists(p):
        d=str(json.load(open(p,encoding='utf-8-sig')).get('demo') or ''); b=os.path.splitext(os.path.basename(d.replace('\\','/')))[0]
        if len(b)>3: N.setdefault(b,'demo')
    return N
def dull(v):
    """A value the importer doesn't read, without any text, however deep."""
    return v if v is None or isinstance(v,(int,float)) else type(v)()
def blank(folder):
    N=found_in(folder); p=os.path.join(folder,'scene.jsonl'); q=p+'.new'
    with open(p,encoding='utf8') as a,open(q,'w',encoding='utf8') as b:
        for l in a:
            r=json.loads(l)
            if 'viewedSteamId' in r: r['viewedSteamId']='0'
            for e in r.get('entities',[]):
                if e.get('label'): e['label']=N[e['label']]
            t=json.dumps(r,separators=(',',':')); b.write(ID.sub('0',t)+'\n')
    os.replace(q,p); m=os.path.join(folder,'manifest.json')
    if os.path.exists(m):
        d=json.load(open(m,encoding='utf-8-sig')); d={k:v if k in SAID and isinstance(v,str) else dull(v) for k,v in d.items()}; 'demo' in d and d.update(demo='demo.dem')
        with open(m,'w',encoding='utf8') as f: f.write(ID.sub('0',json.dumps(d)))
    return N
def texts():
    """Every name, note and text property in the open file: (where, text)."""
    import bpy; seen=set()
    for prop in sorted((p for p in bpy.data.bl_rna.properties if p.type=='COLLECTION'),key=lambda p:p.identifier=='all_ids'):   # all_ids holds the others' things again
        for x in getattr(bpy.data,prop.identifier):
            if not isinstance(x,bpy.types.ID) or x.as_pointer() in seen: continue
            seen.add(x.as_pointer())
            yield prop.identifier,x.name
            for k in x.keys():
                if isinstance(x[k],str): yield prop.identifier+' property',x[k]
            for s in getattr(x,'slots',None) or []:
                if hasattr(s,'name_display'): yield 'action slot',s.name_display
            for s in getattr(x,'timeline_markers',None) or []: yield 'marker',s.name
            for k in('filepath','filepath_raw'):
                if isinstance(getattr(x,k,None),str): yield prop.identifier+' path',os.path.basename(getattr(x,k).replace('\\','/').rstrip('/'))   # its folder is this computer's, not the recording's
            if isinstance(x,bpy.types.Text): yield 'text',x.as_string()
            if getattr(x,'animation_data',None):
                for t in x.animation_data.nla_tracks:
                    yield 'track',t.name
                    for s in t.strips: yield 'strip',s.name
            T=x if isinstance(x,bpy.types.NodeTree) else getattr(x,'node_tree',None)
            for n in (T.nodes if T else []):
                yield 'node',n.label
                if FOLLOWS.sub('',n.name)!=n.bl_rna.name: yield 'node',n.name   # Blender names a node after its kind: "Math", "Mix"
# A nickname can also be a word: "Gun" stands in the add-on's own "Gun space", "nuke" in every name of a map. So where a nickname is found, the
# names that are known to come from somewhere else are taken out of the text first, and what is left must not hold it. Only what is known is let
# through: a text that is the nickname and nothing else always stops, whoever wrote it, and so does any text in a place that isn't in NAMED.
# A marker may only be the name of a weapon or an event of this recording, whole.
NAMED=frozenset(a+b for a in('objects','meshes','curves','materials','node_groups','images','lights','cameras','collections','scenes','worlds','actions','armatures','shape_keys','volumes') for b in('',' property'))|{'node','action slot'}
LETTER=r'[^\W\d_]'
def packed(p):
    """The paths of all files in one of the game's packages, from its list of contents: 'materials/x.vmat'."""
    out=[]
    with open(p,'rb') as f:
        mark,version,size=struct.unpack('<III',f.read(12))
        if mark!=0x55aa1234 or version not in(1,2): return out
        version==2 and f.read(16); T=f.read(size)
    i=0
    def word():
        nonlocal i; j=T.index(0,i); w=T[i:j].decode('utf8','replace'); i=j+1; return w
    while ext:=word():
        while folder:=word():
            while name:=word(): i+=18+struct.unpack_from('<H',T,i+4)[0]; out.append(f"{folder}/{name}.{ext.removesuffix('_c')}")
    return out
@functools.cache
def program():
    """The fixed texts in this add-on's own program."""
    K=set()
    for where,_,files in os.walk(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
        for n in files:
            if n.endswith('.py'):
                with open(os.path.join(where,n),encoding='utf-8-sig') as f: K.update(x.value.strip() for x in ast.walk(ast.parse(f.read())) if isinstance(x,ast.Constant) and isinstance(x.value,str) and len(x.value)<100)
    return K
def known(folder,local):
    """Names that can't come from a player, each from the place it was written first: the game's files, what the importer made of this recording's map
    and models, the files it keeps, the recording's list of models and weapons, and this add-on's own program. Second, what the importer writes on markers."""
    import bpy; K=set(); models=set(); marks=set(); game,cache=str(local['game']),str(local['cache'])
    with open(os.path.join(folder,'scene.jsonl'),encoding='utf8') as f:
        for r in map(json.loads,f): models.update(a['model'] for a in r.get('assets',[]) if a.get('model')); marks.update(e.get('weapon') or str(e.get('kind','')).replace('_',' ') for e in r.get('events',[]))
    with open(os.path.join(folder,'manifest.json'),encoding='utf-8-sig') as f: level=str(json.load(f).get('map') or '')
    level=os.path.splitext(os.path.basename(level.replace('\\','/')))[0]; stem=lambda p:p.rsplit('/',1)[-1].rsplit('.',1)[0]; own={stem(m) for m in models}; K|=models|marks|{x.replace('_',' ') for x in own}; level and K.add(level)
    for p in('pak01_dir.vpk',os.path.join('maps',level+'.vpk')):
        p=os.path.join(game,p)
        if os.path.isfile(p):
            for x in packed(p): K.add(x); K.add(stem(x))
    for where,_,files in os.walk(cache):
        K.update(files); f=os.path.basename(where).rsplit('-',1)[0]
        if f in own or level and f.startswith(level):
            for n in files:
                if n.endswith('.blend'):
                    with bpy.data.libraries.load(os.path.join(where,n)) as (has,_): K.update(FOLLOWS.sub('',str(x)) for k in dir(has) for x in getattr(has,k))
    return K|program(),marks
FOLLOWS=re.compile(r'(Action)?(\.\d{3,})?$')   # Blender's own endings: an object's animation, and a second thing of the same name
def folded(t): return ' '.join(t.split())   # as the importer writes a nickname
class Check:
    """Made before the import: the names of Blender's own window are there already. `sources`() gives known()'s names, read only when a nickname is found."""
    def __init__(self,N,sources=None):
        self.N={folded(k) for k in N if folded(k)}; self.window={x for x in texts() if x[0] in('screens','workspaces','window_managers')}; self.sources=sources; self.K=self.marks=None; self.rest={}
        self.stand_ins=re.compile('('+'|'.join(sorted((re.escape(v) for v in N.values() if v.startswith('Player ')),key=len,reverse=True) or ['(?!)'])+r')(?!\d)')
    def without(self,k,t):
        """t without the known names that k is only a part of."""
        if k not in self.rest:
            core=re.sub(r'^[\W\d_]+|[\W\d_]+$','',k); self.rest[k]=sorted((x for x in self.K if k in x and re.sub(r'^[\W\d_]+|[\W\d_]+$','',x)!=core),key=len,reverse=True)
        for x in self.rest[k]:
            if x in t: t=re.sub(f'(?<!{LETTER}){re.escape(x)}(?!{LETTER})','\0',t)
        return self.stand_ins.sub('\0',t)
    def holds(self,where,t):
        if ID.search(t): return True
        t=folded(t); bare=FOLLOWS.sub('',t)
        for k in self.N:
            if k in(t,bare): return True
            if len(k)<3 or k not in t: continue
            if self.K is None: self.K,self.marks=self.sources() if self.sources else ((),())
            if not(where=='marker' and t in self.marks or where in NAMED and k not in self.without(k,bare)): return True
        return False
    def left(self):
        """Where a name or ID still is: {place: how often}. Empty means clean."""
        C={}
        for x in texts():
            if x[1] and x not in self.window and self.holds(*x): C[x[0]]=C.get(x[0],0)+1
        return C
