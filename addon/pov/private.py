"""Keeps players' names, SteamIDs and the demo's file name out of a scene. blank(folder) rewrites the working copy of a recording before it is
imported and returns what was taken out; check(found) searches the open scene for it; clean(found) removes it from a scene imported earlier.
Nothing here prints a name."""
import json,os,re
ID=re.compile(r'7656119\d{10}')
SAID=('tool','status','map','sceneData','cameraSource')    # the manifest's texts the importer reads; any other, such as its notes, could hold a name
def found_in(folder):
    """What must not reach the scene: {original: stand-in}."""
    N={}; who={}
    for l in open(os.path.join(folder,'scene.jsonl'),encoding='utf8'):
        r=json.loads(l)
        if r.get('viewedSteamId'): N.setdefault(str(r['viewedSteamId']),'0')
        for e in r.get('entities',[]):
            if e.get('label'): who.setdefault(e['label'],f'Player {len(who)+1}')
    N.update(who); p=os.path.join(folder,'manifest.json')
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
def texts(everything=False):
    """Every name, note and text property in the open file: (where, text, setter or None)."""
    import bpy
    for prop in bpy.data.bl_rna.properties:
        if prop.type!='COLLECTION': continue
        for x in getattr(bpy.data,prop.identifier):
            if not isinstance(x,bpy.types.ID): continue
            yield prop.identifier,x.name,(None if x.library else lambda v,x=x:setattr(x,'name',v))
            for k in list(x.keys()):
                if isinstance(x[k],str): yield prop.identifier+' property',x[k],lambda v,x=x,k=k:x.__setitem__(k,v)
            for s in getattr(x,'slots',None) or []: hasattr(s,'name_display') and (yield 'action slot',s.name_display,lambda v,s=s:setattr(s,'name_display',v))
            for s in getattr(x,'timeline_markers',None) or []: yield 'marker',s.name,lambda v,s=s:setattr(s,'name',v)
            for k in('filepath','filepath_raw'):
                if isinstance(getattr(x,k,None),str): yield prop.identifier+' path',os.path.basename(getattr(x,k).replace('\\','/').rstrip('/')),None   # its folder is this computer's, not the recording's
            if isinstance(x,bpy.types.Text): yield 'text',x.as_string(),lambda v,x=x:x.from_string(v)
            if getattr(x,'animation_data',None):
                for t in x.animation_data.nla_tracks:
                    yield 'track',t.name,lambda v,t=t:setattr(t,'name',v)
                    for s in t.strips: yield 'strip',s.name,lambda v,s=s:setattr(s,'name',v)
            T=x if isinstance(x,bpy.types.NodeTree) else getattr(x,'node_tree',None)
            for n in (T.nodes if T else []):
                yield 'node',n.label,lambda v,n=n:setattr(n,'label',v)
                yield 'node',n.name,lambda v,n=n:setattr(n,'name',v)
def hits(text,N): return bool(ID.search(text)) or any(k in text for k in N if len(k)>2) or text in N
def check(N):
    """Where a name or ID still is: {place: how often}. Empty means clean."""
    C={}
    for where,t,_ in texts():
        if t and hits(t,N): C[where]=C.get(where,0)+1
    return C
def clean(N):
    n=0
    for where,t,put in list(texts()):
        if t and put and hits(t,N):
            for k in sorted(N,key=len,reverse=True): t=t.replace(k,N[k]) if len(k)>2 or t==k else t
            put(ID.sub('0',t)); n+=1
    return n
