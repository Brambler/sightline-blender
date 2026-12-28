"""Where bullets land: CS2's own sparks, dots, dust, chips and holes, played from the particle files of the installed game (fx_sim.py) and
shown one set per frame. The surface decides which: each map material names its own. The hole darkens or lightens what is behind it, so it
sits in the wall's own light and shade. Pictures and numbers are read from the local game into `folder` and stay there."""
import bpy,os,re,json,math,random,subprocess,sys,time,numpy as np
from mathutils import Vector,Quaternion,Matrix,Euler
import fx_sim as F,game_files
U=.0254
# surface: effect, hole pictures and their widths in units (from CS2's decal materials)
METAL=[('metal/metal%d'%i,6.6) for i in(1,2,3,4)]; CONCRETE=[('concrete/concrete%d'%i,w) for i,w in((1,5.8),(2,6.9),(3,6.9),(4,6.9),(5,6.9))]; PLASTER=[('plaster/plaster%d'%i,w) for i,w in((1,9.2),(2,8.1),(3,5.8),(4,6.9))]
KINDS=dict(metal=('impact_metal',METAL),concrete=('impact_concrete',CONCRETE),plaster=('impact_plaster_high',PLASTER),brick=('impact_brick',CONCRETE),dirt=('impact_dirt',CONCRETE),wood=('impact_wood',PLASTER),glass=('impact_glass',[]))
WORDS=(('glass','glass'),('concrete','concrete'),('asphalt','concrete'),('tile','concrete'),('metal','metal'),('grate','metal'),('chain','metal'),('duct','metal'),('vent','metal'),('pipe','metal'),('rail','metal'),('crate','metal'),('silo','metal'),('corrugated','metal'),('door','metal'),('trim','metal'),('truck','metal'),('plaster','plaster'),('sheetrock','plaster'),('drywall','plaster'),('paint','plaster'),('ceiling','plaster'),('brick','brick'),('wood','wood'),('dirt','dirt'),('grass','dirt'),('sand','dirt'),('gravel','dirt'))
def kind(material,name=''):
    """What the game says the surface is, else a guess from the material's name."""
    v=material.get('vmat') if material else None; v=v.to_dict() if hasattr(v,'to_dict') else v or {}; told=' '.join(str(x) for k,g in v.items() if isinstance(g,dict) for q,x in g.items() if 'PhysicsSurface' in q)
    for text in(told,(material.name if material else '')+' '+name):
        for w,k in WORDS:
            if w in text.lower(): return k
        if text is told and told: return 'concrete'
    return 'concrete'
class Files:
    """Particle files and pictures, fetched from the game once."""
    def __init__(s,folder,cli,pak): s.d,s.cli,s.pak,s.doc,s.pic=folder,str(cli),str(pak),{},{}; os.makedirs(folder,exist_ok=True)
    def fetch(s,names):
        miss=[n for n in dict.fromkeys(names) if not any(os.path.exists(os.path.join(s.d,p)) for p in(n,n[:-5]+'.png',n[:-5]+'.mks'))]
        game_files.exports(s.cli,s.pak,miss,s.d)
    def read(s,n):
        if n not in s.doc:
            from blender_take_skins import parse_kv3
            s.fetch([n]); s.doc[n]=parse_kv3(open(os.path.join(s.d,n),encoding='utf-8-sig').read())
        return s.doc[n]
    def tree(s,*roots):
        """Files and their children, fetched one level at a time."""
        todo=list(roots); done=[]
        while todo:
            s.fetch(todo); done+=todo; todo=[c['m_ChildRef'] for n in todo for c in F.on(s.read(n),'Children') if c.get('m_ChildRef') and not any(k in c['m_ChildRef'] for k in('hit_darken','_cheap')) and c['m_ChildRef'] not in done]
        return done
    def ahead(s,roots,more=(),skip=(),alone=()):
        """What these effects are going to ask for, in a few runs of the reader. Asked for one by one, a computer's first player's view took 100 runs and as many seconds.
        `alone`: effects without what they set off. `more`: other files. Nothing depends on this: what isn't there afterwards is fetched when it is needed."""
        try:
            s.fetch([*roots,*alone])
            R_=[r for n in dict.fromkeys([*s.tree(*dict.fromkeys(roots)),*alone]) if not any(k in n for k in skip) for r in F.on(s.read(n),'Renderers')]
            s.fetch([*more,*(x for r in R_ for x in(F.texture(r),(F.wisps(r,0.,0.) or [None])[0]) if x)])
        except (OSError,ValueError,LookupError,TypeError,AttributeError,subprocess.SubprocessError) as e: print('ONE effects not read ahead:',type(e).__name__,str(e)[:200])
    def chips(s,name='models/particle/flecks3.vmdl'):
        """CS2's stone chips: [(corners in units, triangles, normals, colours)]"""
        if hasattr(s,'lumps'): return s.lumps
        g=os.path.join(s.d,name[:-5]+'.glb')
        if not os.path.exists(g): game_files.export(s.cli,s.pak,[name],s.d,'--gltf_export_format','glb','--gltf_export_materials')
        s.lumps=[]; b=open(g,'rb').read(); n=int.from_bytes(b[12:16],'little'); j=json.loads(b[20:20+n]); raw=b[28+n:]; pic=next((i for i in j.get('images',[]) if '_color' in (i.get('uri') or '')),None); T=None
        if pic: i=bpy.data.images.load(os.path.join(os.path.dirname(g),pic['uri'])); i.scale(256,256); T=np.array(i.pixels[:]).reshape(256,256,4)[:,:,:3]; bpy.data.images.remove(i)
        def acc(k):
            a=j['accessors'][k]; v=j['bufferViews'][a['bufferView']]; w={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]; t={5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]; z=np.dtype(t).itemsize*w; st=v.get('byteStride') or z; o=v.get('byteOffset',0)+a.get('byteOffset',0)
            return np.stack([np.frombuffer(raw,t,w,o+q*st) for q in range(a['count'])])
        for m in j['meshes']:
            p=m['primitives'][0]; A=p['attributes']; V=acc(A['POSITION'])/U; N=acc(A['NORMAL']); uv=acc(A['TEXCOORD_0'])%1 if T is not None and 'TEXCOORD_0' in A else None; C=np.array([lin(T[int((1-q[1])*255.9)%256,int(q[0]*255.9)]) for q in uv]) if uv is not None else np.full((len(V),3),.12); s.lumps.append((V-V.mean(0),acc(p['indices']).reshape(-1,3),N,C))
        return s.lumps
    def picture(s,n):
        """(image, cells across, frames of each sequence)"""
        if n=='soft' and n not in s.pic:   # a round glow, for what CS2 only draws into its blurred bloom
            y,x=np.mgrid[-1:1:128j,-1:1:128j]; g=np.clip((np.exp(-4.5*(x*x+y*y))-math.exp(-4.5))/(1-math.exp(-4.5)),0,1); i=bpy.data.images.new('Soft glow',128,128,alpha=True,float_buffer=True); i.alpha_mode='CHANNEL_PACKED'; i.colorspace_settings.name='Non-Color'; i.pixels.foreach_set(np.dstack([np.ones_like(g)]*3+[g]).astype('f4').ravel()); i.pack(); s.pic[n]=(i,1,[1])
        if n not in s.pic:
            s.fetch([n]); m=os.path.join(s.d,n[:-5]+'.mks'); p=os.path.join(s.d,n[:-5]+'.png')
            if os.path.exists(m):
                s.pic[n]=sheet(m)
            elif os.path.exists(p): i=bpy.data.images.load(p,check_existing=True); i.alpha_mode='CHANNEL_PACKED'; s.pic[n]=(i,1,[1])
            else: s.pic[n]=None
        return s.pic[n]
def sheet(file,most=256):
    """All pictures of a sprite sheet in one image of equal cells: (image, cells across, frames of each sequence)."""
    from pathlib import Path
    from blender_take_particles import sheet_frames
    S=sheet_frames(Path(file)); P=[p for q in S for p in q]; w=math.ceil(math.sqrt(len(P))); out=file[:-4]+'.cells.png'
    if not os.path.exists(out):
        I=[bpy.data.images.load(str(p)) for p in P]; h=[min(max(i.size[k] for i in I),most) for k in(0,1)]; A=np.zeros((h[1]*w,h[0]*w,4),'f4')
        for k,i in enumerate(I):
            tuple(i.size)==tuple(h) or i.scale(*h); a=np.empty(h[0]*h[1]*4,'f4'); i.pixels.foreach_get(a); r,c=divmod(k,w); r=w-1-r; A[r*h[1]:(r+1)*h[1],c*h[0]:(c+1)*h[0]]=a.reshape(h[1],h[0],4); i.buffers_free()   # Blender counts rows from the bottom
        bpy.data.batch_remove(I)   # one by one, each looks through the whole scene for who uses it
        o=bpy.data.images.new('sheet',h[0]*w,h[1]*w,alpha=True); o.alpha_mode='CHANNEL_PACKED'; o.pixels.foreach_set(A.ravel()); o.filepath_raw=out; o.file_format='PNG'; o.save(); bpy.data.images.remove(o)
    i=bpy.data.images.load(out,check_existing=True); i.alpha_mode='CHANNEL_PACKED'; return i,w,[len(q) for q in S]
def lin(c): return [x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c]
def nodes(name):
    m=bpy.data.materials.new(name); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); m.cycles.emission_sampling='NONE'; return m,t.nodes.new,t.links.new
def card_material(pic,add,ramp=None,lum=False,mix=1.,grey=0.,chan='',soft=False,wisps=None):
    """Colour and strength in the 'fx' colour attribute (alpha = opacity), picture through UVMap."""
    m,N,L=nodes('Impact '+pic.name+(' glow' if add else '')); a=N('ShaderNodeAttribute'); a.attribute_name='fx'; i=N('ShaderNodeTexImage'); i.image=pic; i.extension='EXTEND'; x=N('ShaderNodeMix'); x.data_type='RGBA'; x.blend_type='MULTIPLY'; R=[s for s in x.inputs if s.type=='RGBA']; next(s for s in x.inputs if s.name=='Factor' and s.type=='VALUE').default_value=1
    L(a.outputs['Color'],R[0]); L(i.outputs['Color'],R[1])
    if ramp:   # CS2 looks the colour up by the picture's brightness
        g=N('ShaderNodeSeparateColor'); L(i.outputs['Color'],g.inputs[0]); k=N('ShaderNodeMath'); k.operation='POWER'; k.inputs[1].default_value=1. if lum else 1/2.2; L(g.outputs[0],k.inputs[0]); v=N('ShaderNodeValToRGB'); L(k.outputs[0],v.inputs[0]); E=v.color_ramp.elements; S=sorted(ramp)[:32]; [E.new(.5) for _ in range(len(S)-2)]
        for e_,(p_,c_) in zip(E,S if len(S)>1 else S*2): e_.position=p_; e_.color=(*lin(c_),1)
        if mix<1:   # half the ramp, half the picture's own colour
            h=N('ShaderNodeMix'); h.data_type='RGBA'; h.inputs[0].default_value=mix; q=[z for z in h.inputs if z.type=='RGBA']; L(i.outputs['Color'],q[0]); L(v.outputs[0],q[1]); L(next(z for z in h.outputs if z.type=='RGBA'),R[1])
        else: L(v.outputs[0],R[1])
    if grey: h=N('ShaderNodeHueSaturation'); h.inputs['Saturation'].default_value=1-grey; L(R[1].links[0].from_socket,h.inputs['Color']); L(h.outputs[0],R[1])
    o=N('ShaderNodeMath'); o.operation='MULTIPLY'; L(i.outputs['Alpha'],o.inputs[0])
    if lum:   # what shows is what is bright
        y=N('ShaderNodeRGBToBW'); L(i.outputs['Color'],y.inputs[0]); g=N('ShaderNodeMath'); g.operation='POWER'; g.inputs[1].default_value=1.; L(y.outputs[0],g.inputs[0]); w=N('ShaderNodeMath'); w.operation='MULTIPLY'; L(g.outputs[0],w.inputs[0]); L(i.outputs['Alpha'],w.inputs[1]); L(w.outputs[0],o.inputs[0])
    if chan=='RALPHA': g=N('ShaderNodeSeparateColor'); L(i.outputs['Color'],g.inputs[0]); L(g.outputs[0],o.inputs[0])   # opacity is in the red
    if wisps:   # (picture, taken away or multiplied, pictures per side in pic, scale, turn): holes eaten into the smoke; the 'wisps' attribute has each card's offsets and how much
        P,away,cells,scale,turn=wisps; k=N('ShaderNodeAttribute'); k.attribute_name='wisps'; j=N('ShaderNodeSeparateXYZ'); L(k.outputs['Vector'],j.inputs[0]); z=N('ShaderNodeCombineXYZ'); L(j.outputs[0],z.inputs[0]); L(j.outputs[1],z.inputs[1])
        u=N('ShaderNodeUVMap'); u.uv_map='UVMap'; V=lambda op,v=None:(lambda n:(setattr(n,'operation',op),v is not None and setattr(n.inputs[1],'default_value',v),n)[-1])(N('ShaderNodeVectorMath')); q=V('MULTIPLY',(cells,cells,0)); L(u.outputs[0],q.inputs[0]); f=V('FRACTION'); L(q.outputs[0],f.inputs[0]); c=V('SUBTRACT',(.5,.5,0)); L(f.outputs[0],c.inputs[0]); M_=N('ShaderNodeMapping'); M_.inputs['Scale'].default_value=(scale,scale,1); M_.inputs['Rotation'].default_value=(0,0,turn); L(c.outputs[0],M_.inputs[0]); s=V('ADD'); L(M_.outputs[0],s.inputs[0]); L(z.outputs[0],s.inputs[1])
        w=N('ShaderNodeTexImage'); w.image=P; w.extension='REPEAT'; L(s.outputs[0],w.inputs[0]); T=lambda op,x,y_:(lambda n:(setattr(n,'operation',op),[L(v,n.inputs[i]) if hasattr(v,'node') else setattr(n.inputs[i],'default_value',v) for i,v in enumerate((x,y_))],n.outputs[0])[-1])(N('ShaderNodeMath'))
        base=o.inputs[0].links[0].from_socket; e_=T('MULTIPLY',w.outputs['Alpha'],j.outputs[2]) if away else T('MULTIPLY',base,T('MULTIPLY',T('SUBTRACT',1.,w.outputs['Alpha']),j.outputs[2])); L(T('MAXIMUM',T('SUBTRACT',base,e_),0.),o.inputs[0])
    L(a.outputs['Alpha'],o.inputs[1])
    if soft:   # fades out where the card meets what is behind it, see Solid
        b=N('ShaderNodeAttribute'); b.attribute_name='room'; g=N('ShaderNodeMath'); g.operation='MULTIPLY'; g.use_clamp=False; h=N('ShaderNodeClamp'); L(b.outputs['Fac'],h.inputs[0]); L(a.outputs['Alpha'],g.inputs[0]); L(h.outputs[0],g.inputs[1])
        if soft is not True:   # where the picture is thin, it takes more room
            y=N('ShaderNodeMath'); y.operation='MULTIPLY'; L(o.inputs[0].links[0].from_socket,y.inputs[0]); L(a.outputs['Alpha'],y.inputs[1]); w=N('ShaderNodeMath'); w.operation='MULTIPLY_ADD'; w.inputs[1].default_value=soft; w.inputs[2].default_value=-soft; L(y.outputs[0],w.inputs[0]); v=N('ShaderNodeMath'); L(b.outputs['Fac'],v.inputs[0]); L(w.outputs[0],v.inputs[1]); L(v.outputs[0],h.inputs[0])
        L(g.outputs[0],o.inputs[1])
    e=N('ShaderNodeEmission'); L(next(s for s in x.outputs if s.type=='RGBA'),e.inputs[0]); t=N('ShaderNodeBsdfTransparent'); z=N('ShaderNodeOutputMaterial')
    if add: L(o.outputs[0],e.inputs[1]); s=N('ShaderNodeAddShader'); L(e.outputs[0],s.inputs[0]); L(t.outputs[0],s.inputs[1])
    else: s=N('ShaderNodeMixShader'); L(o.outputs[0],s.inputs[0]); L(t.outputs[0],s.inputs[1]); L(e.outputs[0],s.inputs[2])
    L(s.outputs[0],z.inputs['Surface']); return m
def chip_material():
    m,N,L=nodes('Impact chip'); a=N('ShaderNodeAttribute'); a.attribute_name='fx'; e=N('ShaderNodeEmission'); L(a.outputs['Color'],e.inputs[0]); o=N('ShaderNodeOutputMaterial'); L(e.outputs[0],o.inputs['Surface']); return m
def hole_material(folder,name,wall,own=.3,shine=.04):
    """What is behind, times hole colour over wall colour: the light on it stays the wall's. The .04 is the shine both share; a third keeps the wall's own hue, as CS2's holes do."""
    v=open(os.path.join(folder,'materials','decals',name+'.vmat')).read(); f=lambda k:(lambda q:q and os.path.join(folder,q.group(1)))(re.search('"'+k+r'"\s+"([^"]+\.png)"',v)); m,N,L=nodes('Hole '+name)
    def tex(p,srgb): i=bpy.data.images.load(p,check_existing=True); i.colorspace_settings.name='sRGB' if srgb else 'Non-Color'; x=N('ShaderNodeTexImage'); x.image=i; x.extension='EXTEND'; return x
    c=tex(f('TextureColor'),True); a=tex(f('TextureTranslucency'),False); ao=f('TextureAmbientOcclusion') and tex(f('TextureAmbientOcclusion'),False); g=N('ShaderNodeVectorMath'); g.operation='ADD'; L(c.outputs[0],g.inputs[0]); g.inputs[1].default_value=(shine,)*3; d=N('ShaderNodeVectorMath'); d.operation='DIVIDE'; L(g.outputs[0],d.inputs[0]); lw=.2126*wall[0]+.7152*wall[1]+.0722*wall[2]; d.inputs[1].default_value=[1/((1-own)/(x+shine)+own/(lw+shine)) for x in wall]; out=d.outputs[0]
    if ao: k=N('ShaderNodeVectorMath'); k.operation='MULTIPLY'; L(out,k.inputs[0]); L(ao.outputs[0],k.inputs[1]); out=k.outputs[0]
    t0=N('ShaderNodeBsdfTransparent'); t1=N('ShaderNodeBsdfTransparent'); L(out,t1.inputs[0]); s=N('ShaderNodeMixShader'); L(a.outputs[0],s.inputs[0]); L(t0.outputs[0],s.inputs[1]); L(t1.outputs[0],s.inputs[2]); o=N('ShaderNodeOutputMaterial'); L(s.outputs[0],o.inputs['Surface']); return m
def wall_colour(m,cache={}):
    """Average colour of a map material, for the holes."""
    if m is None: return (.35,.35,.35)
    if m.name not in cache:
        c=(.35,.35,.35); T=m.node_tree.nodes if m.node_tree else []; b=next((x for x in T if x.bl_idname=='ShaderNodeTexImage' and x.label=='BASE COLOR' and x.image),None); k=next((x for x in T if x.bl_idname=='ShaderNodeMix' and x.label=='Color Factor'),None)
        if b:
            i=b.image.copy(); i.scale(8,8); p=np.array(i.pixels[:]).reshape(-1,4)[:,:3].mean(0); bpy.data.images.remove(i); c=lin(p) if b.image.colorspace_settings.name=='sRGB' else list(p); f=k and next((s for s in k.inputs if s.type=='RGBA' and s.name=='B' and not s.is_linked),None); c=[x*y for x,y in zip(c,f.default_value[:3])] if f else c
        elif T:
            q=next((x for x in T if x.bl_idname=='ShaderNodeBsdfPrincipled'),None); c=q.inputs['Base Color'].default_value[:3] if q else c
        cache[m.name]=tuple(c)
    return cache[m.name]
def first_hit(scene,dg,o,d,skip,far=200.):
    """Nearest solid thing: (point, normal, object, material)."""
    left=far
    while left>0:
        ok,p,n,i,ob,_=scene.ray_cast(dg,o,d,distance=left)
        if not ok: return None
        if ob.name in skip or ob.hide_render or 'overlay' in ob.name.lower() or not ob.visible_camera: left-=(p-o).length+1e-3; o=p+d*1e-3; continue
        e=ob.evaluated_get(dg); me=e.data; k=me.polygons[i].material_index if hasattr(me,'polygons') and i<len(me.polygons) else 0; m=e.material_slots[k].material if k<len(e.material_slots) else None
        return p,(-n if n.dot(d)>0 else n),ob,m
def hole(scene,dg,p,n,size,turn,material,skip,cells=6):
    """A square laid over whatever the wall does there."""
    x=n.orthogonal().normalized(); y=n.cross(x); x,y=x*math.cos(turn)+y*math.sin(turn),y*math.cos(turn)-x*math.sin(turn); V=[]; ok=[]; uv=[]
    for j in range(cells+1):
        for i in range(cells+1):
            q=p+(x*(i/cells-.5)+y*(j/cells-.5))*size+n*size*.6; h=first_hit(scene,dg,q,-n,skip,size*1.2); V.append(h[0]+n*.0012 if h else q); ok.append(h is not None and h[1].dot(n)>.2); uv.append((i/cells,j/cells))
    w=cells+1; faces=[f for f in((j*w+i,j*w+i+1,(j+1)*w+i+1,(j+1)*w+i) for j in range(cells) for i in range(cells)) if all(ok[k] for k in f)]
    if not faces: return None
    me=bpy.data.meshes.new('Hole'); me.from_pydata([v-p for v in V],[],faces); l=me.uv_layers.new(name='UVMap'); l.data.foreach_set('uv',[c for f in faces for k in f for c in uv[k]]); me.materials.append(material); return me
def camera_path(scene):
    """The camera's place per frame. Read from its own keys where it has them: stepping a whole map takes seconds."""
    import steady_light
    c=scene.camera; C={}
    for _,k in steady_light.fcurves(c) if c.animation_data and c.animation_data.action else []: C[(k.data_path,k.array_index)]=k
    p='rotation_quaternion' if c.rotation_mode=='QUATERNION' else 'rotation_euler'; n=4 if p[9]=='q' else 3
    if c.parent is None and not c.constraints and all(('location',i) in C for i in range(3)) and all((p,i) in C for i in range(n)):
        def at(f):
            r=[C[(p,i)].evaluate(f) for i in range(n)]; r=Quaternion(r).normalized() if n==4 else Euler(r,c.rotation_mode).to_quaternion(); return Matrix.Translation([C[('location',i)].evaluate(f) for i in range(3)])@r.to_matrix().to_4x4()
        f=scene.frame_current; scene.frame_set(f); d=max(abs(a-b) for x,y in zip(at(f),c.matrix_world) for a,b in zip(x,y))
        if d<1e-3: return at
    def slow(f): scene.frame_set(f); return c.matrix_world.copy()
    print('ONE camera has no plain keys: stepping the scene'); return slow
def light_at(local,scene):
    """CS2's stored light at a point: a function of a point in metres giving six colours, or None."""
    import probe_light
    from pathlib import Path
    from blender_take import SOURCE_TO_BLENDER,SOURCE_UNIT
    from blender_take_lightprobes import load_probe_sampler
    name=os.path.splitext(scene.get('mvm_map_asset',''))[0]; pak=Path(str(local['game']))/'maps'/(name+'.vpk'); d=probe_light.metadata(str(local['cache']),name); s=load_probe_sampler(d,pak,Path(str(local['source2viewer'])),Path(str(local['cache']))) if d and pak.exists() else None
    back=SOURCE_TO_BLENDER.transposed()*(1/SOURCE_UNIT); return (lambda p:(lambda c:[(.35,)*3]*6 if c is None else c)(s.cube(tuple(back@Vector(p))))) if s else None
def show(o,first,last=None):
    for f,v in((max(first-1,0),True),(first,False),*([(last+1,True)] if last else [])): o.hide_render=v; o.keyframe_insert('hide_render',frame=f)
    o.hide_viewport=False
def plain(o):
    """Seen by the camera only. CS2 shows no such effect in shiny surfaces either, and there a fire makes a frame take three times as long."""
    for k in('visible_shadow','visible_diffuse','visible_glossy','visible_volume_scatter','visible_transmission'): setattr(o,k,False)
class Solid:
    """The map round some points, for how much room there is behind a card. CS2 fades a flame out over its file's m_flFeatheringMaxDist units before it
    meets the ground or a wall; without that it ends in a hard line. A shader ray would do it, but it also stops at the other flames."""
    CELL=.3; GRID=4; LEAD=.3; GROUND=8.; MOST=40.; WIDEN=0.   # metres: a cell, how far in front of a card a wall or the ground may be and still cut it; and parts of soft
    def __init__(s,scene,points,margin=6.):
        from mathutils.bvhtree import BVHTree
        A=np.array(points); lo,hi=A.min(0)-margin,A.max(0)+margin; V=[]; T=[]; base=0; dg=bpy.context.evaluated_depsgraph_get(); skip={o.name for n in('First person in the map','Effects','Viewmodel') for c in [bpy.data.collections.get(n)] if c for o in c.all_objects}; s.faces=0; s.tree=None
        for k in dg.object_instances:
            o=k.object
            if o.type!='MESH' or not len(o.data.polygons) or o.name in skip or o.hide_render or not o.visible_camera or 'overlay' in o.name.lower() or body(o.original): continue
            W=np.array(k.matrix_world); B=np.array([c[:] for c in o.bound_box])@W[:3,:3].T+W[:3,3]
            if (B.max(0)<lo).any() or (B.min(0)>hi).any(): continue
            m=o.data; X=np.empty(len(m.vertices)*3,np.float32); m.vertices.foreach_get('co',X); X=X.reshape(-1,3)@W[:3,:3].T+W[:3,3]; m.calc_loop_triangles(); I=np.empty(len(m.loop_triangles)*3,np.int32); m.loop_triangles.foreach_get('vertices',I); I=I.reshape(-1,3); C=X[I]; I=I[(C.max(1)>=lo).all(1)&(C.min(1)<=hi).all(1)]
            if not len(I): continue
            u,J=np.unique(I,return_inverse=True); V.append(X[u]); T.append(J.reshape(-1,3)+base); base+=len(u)
        if T: T=np.concatenate(T); s.faces=len(T); s.tree=BVHTree.FromPolygons(np.concatenate(V).tolist(),T.tolist(),all_triangles=True)
    def grid(s,eye,E4,soft,n):
        """A four-sided card as n by n: (points, room at each, the faces that aren't all behind something, how far along both ways each point is). WIDEN: CS2 asks
        for more room towards a card's edge, and where its picture is thin, in parts of soft; the second is in card_material."""
        T=[(i/n,j/n) for j in range(n+1) for i in range(n+1)]; W=[(E4[0]*(1-u)+E4[1]*u)*(1-v)+(E4[3]*(1-u)+E4[2]*u)*v for u,v in T]; g=[s.room(eye,w,soft)-s.WIDEN*math.hypot(2*u-1,2*v-1) for w,(u,v) in zip(W,T)]
        return W,g,[q for j in range(n) for i in range(n) for q in [(j*(n+1)+i,j*(n+1)+i+1,(j+1)*(n+1)+i+1,(j+1)*(n+1)+i)] if max(g[z] for z in q)>0],T
    def room(s,eye,x,soft,ground=GROUND):
        """Room behind point x as seen from the eye, in parts of soft: 0 on the surface, below 0 behind it, MOST when there is plenty. Below the ground
        it goes on falling, so that between two points it is right too. What only stands in front of the flame, a crate or a post, doesn't count."""
        d=x-eye; far=d.length
        if not s.tree or far<1e-6: return s.MOST
        d/=far; at=max(far*.05,far-ground)
        while True:
            h=s.tree.ray_cast(eye+d*at,d,far-at+soft*s.MOST)
            if h[0] is None: return s.MOST
            at+=h[3]
            if at>far-s.LEAD or abs(h[1].z)>.7 and s.tree.ray_cast(x,Vector((0,0,1)),h[0].z-x.z+.2)[0]: return (at-far)/soft   # the second: x is under that ground
            at+=.002
def drape(solid,eye,x,X,Y,n=16):
    """A glow isn't a thing that stands in the ground: what would be under the ground lies on it. Crates and walls still hide it. (points, faces)"""
    W=[x+X*(2*i/n-1)+Y*(2*j/n-1) for j in range(n+1) for i in range(n+1)]
    for z,v in enumerate(W):
        g=solid.room(eye,v,1.,200.)
        if g<.05: l=(v-eye).length; W[z]=eye+(v-eye)*(max(l+g-.05,.1)/l)
    return W,[(j*(n+1)+i,j*(n+1)+i+1,(j+1)*(n+1)+i+1,(j+1)*(n+1)+i) for j in range(n) for i in range(n)]
def per_point(me,C,room,wisps):
    """Colour and room once per point: a third of the memory of once per corner."""
    l=np.empty(len(me.loops),np.int32); me.loops.foreach_get('vertex_index',l)
    for name,kind_,key,v in(('fx','FLOAT_COLOR','color',np.array(C,np.float32)),('room','FLOAT','value',np.array(room,np.float32)[:,None]),('wisps','FLOAT_VECTOR','vector',np.array(wisps,np.float32))): a=np.zeros((len(me.vertices),v.shape[1]),np.float32); a[l]=v; (me.color_attributes if name=='fx' else me.attributes).new(name,kind_,'POINT').data.foreach_set(key,a.ravel())
def draw(S,M,files,mats,Q,chipm=None,name='Impacts'):
    """One mesh of see-through cards facing the camera at M for what the particles show now: (mesh, its place). An effect's sizes (smallest, largest, where it starts to fade) are radius by distance, whatever the lens."""
    eye=M.translation.copy(); rot=M.to_3x3().normalized(); right,up,back=[rot.col[i].copy() for i in range(3)]; V=[]; P=[]; UV=[]; C=[]; I=[]; slots=[]; solid=Q.get('solid'); room=[]; eaten=[]; now=(0.,0.,0.)
    def slot(m): m in slots or slots.append(m); return slots.index(m)
    for z_,(s,cube) in enumerate(S):   # near: Blender draws only one of several cards at one depth
        eaten+=[now]*(len(UV)-len(eaten)); now=(0.,0.,0.)
        near=1-(z_%24)*5e-4; x=Vector(s['x'])*U; l=(x-eye).length; dist=max(-(x-eye).dot(back),.05); r=s['r']*U; share=r/max(l,1e-6); r=min(max(share,s['small']),s['big'])*l; a=s['a']*(1 if s['add'] or s['kind']!='sprite' or s['blood'] else Q['dust']); lo,hi=s['fade']; a*=1 if share<lo else max(0,1-(share-lo)/max(hi-lo,1e-6))
        if a<=.004 or (x-eye).dot(back)>0: continue
        c=lin(s['c']); pw=s['power']*(Q['sparks'] if s['add'] else 1); amb=[sum(k[i] for k in cube)/6 for i in range(3)]
        if s['kind']=='chip':
            rr=random.Random(int(s['rnd']*1e9)); LV,LT,LN,LC=rr.choice(files.chips()); base=len(V); X=np.array(Quaternion(Vector((rr.gauss(0,1),rr.gauss(0,1),rr.gauss(0,1))).normalized(),s['roll']+s['fresh']*math.radians(rr.uniform(700,2000))).to_matrix()); V+=[x+Vector(v) for v in LV@X.T*(r*Q['chip_size'])]; n=LN@X.T; k=slot(chipm); A6=np.array(cube); E=sum((n[:,j:j+1]**2)*np.where(n[:,j:j+1]>=0,A6[j],A6[j+3]) for j in range(3))*LC*np.minimum(c,1)
            for t in LT: t=[int(q) for q in t]; P.append([base+q for q in t]); I.append(k); UV+=[(0,0)]*3; C+=[(*E[q],1) for q in t]; room+=[Solid.MOST]*3 if solid else []
            continue
        pic=files.picture(s['tex']) if s['tex'] else None
        if not pic: continue
        z=s.get('wisps') if solid else None; image,w,sizes=pic; q=s['seq']%len(sizes); cell=sum(sizes[:q])+min(int(s['frame']*sizes[q]),sizes[q]-1); row,cl=divmod(cell,w); ex,ey=.5/image.size[0]*w,.5/image.size[1]*w; u0,u1,v0,v1=(cl+ex)/w,(cl+1-ex)/w,1-(row+1-ey)/w,1-(row+ey)/w; v0,v1=(v1,v0) if s['flip'] else (v0,v1); ramp=s.get('ramp'); key=(image.name,s['add'],tuple(ramp) if ramp else None,s['lum'],s.get('rampmix',1.),s.get('grey',0.),s.get('chan',''),bool(solid and s.get('soft')) and (solid.WIDEN or True),z and (z[0],z[1],round(z[3],1),round(z[4],1))); now=(*z[5],z[2]) if z else now; key in mats or mats.setdefault(key,card_material(image,s['add'],ramp,s['lum'],*key[4:-1],wisps=z and (files.picture(z[0])[0],z[1],w,*key[-1][2:]))); k=slot(mats[key])
        col4=lambda t,al:(*[z*y*pw*(s['lit']*g+1-s['lit']) for z,y,g in zip(c,lin(t),amb)],min(a*al,1)); base=len(V)
        if s['kind']=='trail':
            y=Vector(s['tail'])*U; w_=x-y; side=w_.cross((x+y)/2-eye)
            if side.length<1e-9: continue
            side.normalize(); (hc,ha),(tc,ta)=s['ends']; h1,t1=max(s['head'],.05)*r,max(s['taper'],.05)*r; E4=[eye+(v-eye)*near for v in(y-side*t1,y+side*t1,x+side*h1,x-side*h1)]
            if key[-2] and solid.WIDEN:
                soft=s['soft']*U; g_=[solid.room(eye,v,soft) for v in(*E4,(x+y)/2)]
                if max(g_)<=0: continue
                if min(g_)<1+2.5*solid.WIDEN:
                    W_,g_,F_,T_=solid.grid(eye,E4,soft,min(max(2,math.ceil(max(w_.length,2*h1)/solid.CELL)),solid.GRID)); V+=W_
                    for q in F_: P.append([base+z for z in q]); I.append(k); room+=[g_[z] for z in q]; UV+=[(u0+(u1-u0)*T_[z][0],v0+(v1-v0)*T_[z][1]) for z in q]; C+=[tuple(m*(1-T_[z][1])+o_*T_[z][1] for m,o_ in zip(col4(tc,ta),col4(hc,ha))) for z in q]
                    continue
            room+=[Solid.MOST]*4 if solid else []; V+=E4; UV+=[(u0,v0),(u1,v0),(u1,v1),(u0,v1)]; C+=[col4(tc,ta)]*2+[col4(hc,ha)]*2
        else:
            pull=min(r*.8,dist*.3) if Q.get('pull',True) else 0.; g=(dist-pull)/dist*near; x=eye+(x-eye)*g; r*=g; cs,sn=math.cos(s['roll'])*r,math.sin(s['roll'])*r; X,Y=right*cs+up*sn,up*cs-right*sn; E4=[x-X-Y,x+X-Y,x+X+Y,x-X+Y]
            if solid and s.get('drape'):
                W_,F_=drape(solid,eye,x,X,Y); n=16; V+=W_
                for q in F_: P.append([base+z for z in q]); I.append(k); room+=[solid.MOST]*4; UV+=[(u0+(u1-u0)*(z%(n+1))/n,v0+(v1-v0)*(z//(n+1))/n) for z in q]; C+=[col4((1,1,1),1)]*4
                continue
            if key[-2]:
                soft=s['soft']*U; g_=[solid.room(eye,v,soft) for v in(*E4,x)]
                if max(g_)<=0: continue   # all of it behind something
                if min(g_)<1.5+2.5*solid.WIDEN:   # a grid, so that the fade follows what is behind
                    W_,g_,F_,T_=solid.grid(eye,E4,soft,min(max(2,math.ceil(2*r/solid.CELL)),solid.GRID)); V+=W_
                    for q in F_: P.append([base+z for z in q]); I.append(k); room+=[g_[z] for z in q]; UV+=[(u0+(u1-u0)*T_[z][0],v0+(v1-v0)*T_[z][1]) for z in q]; C+=[col4((1,1,1),1)]*4
                    continue
                room+=[solid.MOST]*4
            elif solid: room+=[Solid.MOST]*4
            V+=E4; UV+=[(u0,v0),(u1,v0),(u1,v1),(u0,v1)]; C+=[col4((1,1,1),1)]*4
        P.append([base,base+1,base+2,base+3]); I.append(k)
    if not P: return None
    me=bpy.data.meshes.new(name); mid=V[0].copy(); me.from_pydata([v-mid for v in V],[],P); me.uv_layers.new(name='UVMap').data.foreach_set('uv',[z for q in UV for z in q]); solid or me.color_attributes.new('fx','FLOAT_COLOR','CORNER').data.foreach_set('color',[z for q in C for z in q]); me.polygons.foreach_set('material_index',I); solid and per_point(me,C,room,eaten+[now]*(len(UV)-len(eaten))); [me.materials.append(m) for m in slots]
    return me,mid
BLOOD=['15_17','15_11','15_03','22_10','15_21','15_17','15_11']   # CS2's own splatter pictures (scripts/decalgroups), 0.9 to 1.4 m wide
def bigger(B,W):
    for p in B.parts: p[F.RADIUS]*=W['cloud_size']; p[F.LIFE]*=W['cloud_time']; p['age']*=W['cloud_time']
    return B
def body(ob): return any(k in ob.name.lower() or k in ' '.join(c.name.lower() for c in ob.users_collection) for k in('player','ragdoll'))
def splatter(scene,dg,b,p,d,W,files,col,holes,skip,R):
    """Blood on the wall behind a hit player, and on the floor under where it flies. Grows over a quarter of a second."""
    skip=set(skip); made=0
    def land(o,v,far):
        for _ in range(12):
            h=first_hit(scene,dg,o,v,skip,far)
            if not h or not body(h[2]): return h
            skip.add(h[2].name)
    rays=[(p+d*.3,(d+Vector([R.gauss(0,W['spread']) for _ in 'xyz'])).normalized(),W['reach'],1.) for _ in range(W['wall'])]+[(p+d*R.uniform(.5,1.2),Vector((0,0,-1)),2.5,.8) for _ in range(W['floor'])]
    for o,v,far,scale in rays:
        h=land(o,v,far)
        if not h: z=land(o,v,60.); print('ONE   no blood stain: nearest surface',z and '%.1f m, %s'%((z[0]-o).length,z[2].name[:40])); continue
        print('ONE   blood stain %.1f m away on'%(h[0]-o).length,h[2].name[:40],h[3] and h[3].name[:40],'at',[round(x,2) for x in h[0]])
        q,n,ob,m=h; name='blood/blood_decals_'+R.choice(BLOOD); files.fetch(['materials/decals/'+name+'.vmat']); a=open(os.path.join(files.d,'materials','decals',name+'.vmat')).read(); w=float(re.search(r'"DecalWorldWidth"\s+"([\d.]+)"',a).group(1)); c=wall_colour(m); key=(name,tuple(round(x,2) for x in c)); key in holes or holes.setdefault(key,hole_material(files.d,name,c,0.,.012)); me=hole(scene,dg,q,n,w*U*scale*W['size_on_wall']*R.uniform(.92,1.08),R.random()*math.tau,holes[key],skip,16)
        if not me: continue
        x=bpy.data.objects.new('Blood splatter',me); x.location=q; col.objects.link(x); plain(x); show(x,b['frame']); made+=1; T=scene.render.fps*b.get('slow',1)
        for t,z in((0,.3),(.08,.62),(.25,1.)): x.scale=(z,)*3; x.keyframe_insert('scale',frame=b['frame']+round(t*T))
    return made
def build(scene,bullets,Q,files,light=None,skip=(),slow=1.,blood=(),W=None):
    """bullets: [{frame, from, dir}] in metres, dir of length 1. light(point)->six colours (+x,+y,+z,-x,-y,-z). slow: how many times slower than life the clip runs."""
    N=scene.frame_end; dt=1/scene.render.fps/slow; R=random.Random(Q['seed']); col=bpy.data.collections.new('Bullet impacts'); (scene.collection.children.get('Effects') or scene.collection).children.link(col); dg=bpy.context.evaluated_depsgraph_get(); live=[]; H=[]; mats={}; holes={}; tally={}; skip=set(skip); splat=0; chipm=chip_material(); at=camera_path(scene)
    for b in bullets:
        scene.frame_set(b['frame']); dg=bpy.context.evaluated_depsgraph_get()
        o,d=Vector(b['from']),Vector(b['dir']).normalized(); h=first_hit(scene,dg,o,d,skip)
        if not h: H.append(None); continue
        p,n,ob,m=h
        if body(ob): H.append(None); continue   # a body: blood, no hole
        k=kind(m,ob.name); fx,pics=KINDS[k]; away=(d-n*2*d.dot(n)).normalized(); H.append(p); tally[k]=tally.get(k,0)+1; cube=[tuple(c) for c in light(p+n*.05)] if light else [(.35,)*3]*6
        if Q['particles']:
            for name in files.tree(f'particles/impact_fx/{fx}.vpcf'): live.append((b['frame'],F.Burst(files.read(name),[x/U for x in p],list(n),list(away),R),cube,None))
        if Q['holes'] and pics:
            name,w=R.choice(pics); files.fetch(['materials/decals/'+name+'.vmat']); c=wall_colour(m); key=(name,tuple(round(x,2) for x in c)); key in holes or holes.setdefault(key,hole_material(files.d,name,c)); me=hole(scene,dg,p,n,w*U*R.uniform(.92,1.08)*Q['hole_size'],R.random()*math.tau,holes[key],skip)
            if me: q=bpy.data.objects.new('Bullet hole',me); q.location=p; col.objects.link(q); plain(q); show(q,b['frame']); skip.add(q.name)
    for k,b in enumerate(blood):   # {frame, at, dir}: a player hit; dir is the bullet's
        d=Vector(b['dir']).normalized(); p=Vector(b['at']); cube=[tuple(c) for c in light(p)] if light else [(.35,)*3]*6; A={0:F.along(d),1:F.along(d),2:F.along(-d)}; live+=[(b['frame'],bigger(F.Burst(files.read(n),[x/U for x in p],list(-d),list(d),R,A),W),cube,W['brightness']) for n in files.tree('particles/blood_impact/%s.vpcf'%b.get('fx','blood_impact_med')) if not any(k in n for k in('screen','decal','flash'))]
        scene.frame_set(b['frame']); dg=bpy.context.evaluated_depsgraph_get(); splat+=splatter(scene,dg,b,p,d,W,files,col,holes,skip,R)
    count=0; seen={}; first=min((f for f,*_ in live),default=1)
    for f in range(first,N+1):
        S=[]
        for f0,B,cube,gain in live:
            if f<f0 or f>f0+Q['seconds']/dt: continue
            for _ in range(max(1,math.ceil(dt*240))): B.step(dt*(.5 if f==f0 else 1)/max(1,math.ceil(dt*240)))   # the shot's own frame shows the first half frame
            S+=[(dict(s,power=s['power']*(gain or 1),blood=gain is not None),cube) for s in B.shapes(Q['glow']) if s['add'] or not (s['bloom'] and gain is not None)]
        if not S: continue
        z=draw(S,at(f),files,mats,Q,chipm)
        if not z: continue
        me,mid=z
        q=bpy.data.objects.new('Impacts %d'%f,me); q.location=mid; col.objects.link(q); plain(q); show(q,f,f); count+=1; seen[f]=len(me.polygons)
    scene.cycles.transparent_max_bounces=max(scene.cycles.transparent_max_bounces,Q['layers']); print('ONE impacts',tally,'players hit',len(blood),'splatters',splat,'frames',count,'most cards',max(seen.values(),default=0)); return H
MARKS=dict(he=('materials/effects/scortch_projected_cheap.vmat',.0030),flash=('materials/decals/scorch1_projected_triplanar.vmat',.0008))   # picture and colour
def scorch(scene,marks,Q,files,skip=()):
    """The black marks grenades leave. marks: [{kind, frame, at (metres)}]; the frame may lie before the clip. As CS2 lays them: a blast three
    ragged splats of 60-80 units, gone after 20-30 s; a flashbang one star of 64 units, 30 s and 10 more to fade."""
    if not marks: return 0
    R=random.Random(Q['seed']); dg=bpy.context.evaluated_depsgraph_get(); col=bpy.data.collections.new('Scorch marks'); (scene.collection.children.get('Effects') or scene.collection).children.link(col); n=0; M={}; skip=set(skip); fps=scene.render.fps; files.fetch([v for v,_ in MARKS.values()]); pics={k:os.path.join(files.d,re.search(r'"TextureTranslucency"\s+"([^"]+)"',open(os.path.join(files.d,v)).read()).group(1)) for k,(v,_) in MARKS.items()}
    for b in marks:
        h=first_hit(scene,dg,Vector(b['at'])+Vector((0,0,.1)),Vector((0,0,-1)),skip,1.5)
        if not h: continue
        x=h[1].orthogonal().normalized(); y=h[1].cross(x); w=wall_colour(h[3]); he=b['kind']=='he'; full=b['frame']+(R.uniform(10,15) if he else 30)*fps; gone=b['frame']+(R.uniform(20,30) if he else 40)*fps
        for k in range(3 if he else 1):
            g=lin([R.uniform(32,96)/255])[0]+.3 if he else 1.; c=[(MARKS[b['kind']][1]*g+.004)/(z+.004) for z in w]; key=(b['kind'],tuple(round(z,3) for z in c))
            if key not in M:
                m,N,L=nodes('Scorch '+b['kind']); i=bpy.data.images.load(pics[b['kind']],check_existing=True); i.colorspace_settings.name='Non-Color'; t=N('ShaderNodeTexImage'); t.image=i; t.extension='CLIP'; o=N('ShaderNodeObjectInfo'); a=N('ShaderNodeMath'); a.operation='MULTIPLY'; a.use_clamp=True; L(t.outputs[0],a.inputs[0]); L(o.outputs['Alpha'],a.inputs[1]); t0=N('ShaderNodeBsdfTransparent'); t1=N('ShaderNodeBsdfTransparent'); t1.inputs[0].default_value=(*c,1); s=N('ShaderNodeMixShader'); L(a.outputs[0],s.inputs[0]); L(t0.outputs[0],s.inputs[1]); L(t1.outputs[0],s.inputs[2]); z=N('ShaderNodeOutputMaterial'); L(s.outputs[0],z.inputs['Surface']); M[key]=m
            u=R.random()*math.tau; r=R.uniform(10,20)*U if he else 0.; p=h[0]+(x*math.cos(u)+y*math.sin(u))*r+h[1]*.0006*k; me=hole(scene,dg,p,h[1],(2*R.uniform(30,40) if he else 64)*U,R.random()*math.tau,M[key],skip,16)
            if not me: continue
            q=bpy.data.objects.new('Scorch mark',me); q.location=p; col.objects.link(q); plain(q); show(q,max(b['frame'],0),int(gone)); skip.add(q.name); n+=1
            for f,v in((full,Q['strength']*(1.4 if he else 1)),(gone,0)): q.color=(1,1,1,v); q.keyframe_insert('color',frame=int(f))
    scene.cycles.transparent_max_bounces=max(scene.cycles.transparent_max_bounces,64); print('ONE scorch marks',n,[(b['kind'],b['frame']) for b in marks]); return n
def line_up(shots,bullets,near=16.,turned=14.):
    """Which bullet is which shot? shots: (demo tick of the frame, eye, view direction in degrees (down, left)); bullets: the same from the demo. The
    shots of a burst come at an even beat, so a neighbour's bullet fits nearly as well: every offset is tried on the whole clip, and of those that
    give (almost) every shot a bullet the one wins whose bullets start nearest the eye. No bullet is used twice. Returns ([bullet's number or None],
    ticks from bullet to picture, what is wrong or None). Where the shots can't be paired for certain nothing is guessed: every shot gets None."""
    tries=[]
    for off in range(-12,31):
        got=[]; far=[]
        for t,eye,look in shots:
            best=None
            for i,(bt,at,aim) in enumerate(bullets):
                if abs(t-bt-off)>1 or i in got: continue
                d=math.dist(at,eye); a=math.hypot(aim[0]-look[0],((aim[1]-look[1]+180)%360-180)*math.cos(math.radians(look[0])))
                if d<near and a<turned and (best is None or (abs(t-bt-off),d)<best[0]): best=((abs(t-bt-off),d),i)
            got.append(best and best[1]); far+= [best[0][1]] if best else []
        if far: tries.append((len(far),sum(far)/len(far),off,got))
    none=[None]*len(shots)
    if not shots: return none,1,None
    if not tries: return none,1,'no shot has a bullet that starts near the eye'
    most=max(x[0] for x in tries); good=sorted((x for x in tries if x[0]>=most*.9),key=lambda x:x[1]+.05*abs(x[2]-1)); n,far,off,got=good[0]
    if n<.8*len(shots): return none,1,f'only {n} of {len(shots)} shots have a bullet'
    for m,w,o,g in good:   # another offset that fits as well: the player stood still in the middle of a burst
        if abs(o-off)>2 and w<far+.25:
            if m>n: n,far,off,got=m,w,o,g
            elif m==n and g!=got: return none,1,f'{off} and {o} ticks fit equally well'
    return got,off,None
def match(scene,shots,extras,position,turn):
    """The demo's own bullets for the shots in view, by the eye's place and direction: ([bullet per shot or None], demo ticks to add for the picture)."""
    at=camera_path(scene); B=extras.get('bullets',[]); t0=scene.get('mvm_demo_in_tick',0); back=turn.inverted(); S=[]
    def degrees(d): return -math.degrees(math.asin(max(-1,min(1,d.z)))),math.degrees(math.atan2(d.y,d.x))
    for f,_ in shots: M=at(f); S.append((t0+f-1,tuple(M.translation/U),degrees((back@-(M.to_3x3().col[2])).normalized())))
    got,off,wrong=line_up(S,[(b['packet_tick'],tuple(position(b['origin'])/U),b['angles'][:2]) for b in B]); out=[]
    for (f,_),i in zip(shots,got):
        if i is None: out.append(None); continue
        a,y=[math.radians(x) for x in B[i]['angles'][:2]]; out.append(dict(frame=f,dir=(turn@Vector((math.cos(a)*math.cos(y),math.cos(a)*math.sin(y),-math.sin(a)))).normalized(),**{'from':position(B[i]['origin'])}))
    scene['ticks_ahead']=off; scene['shots_paired']=wrong or f'{sum(i is not None for i in got)} of {len(got)}'
    if wrong: print("ONE WARNING shots and bullets can't be paired:",wrong,'- each shot goes to the middle of the picture instead')
    return out,off
def add(file,Q,S,local,extras=None,W=None,X=None):
    """Bullet hits (Q) and scorch marks (S) for an imported clip. extras: JSON from the demo with every bullet and grenade; without it bullets go
    where the picture's middle points and there are no scorch marks. Returns {frame: (eye, direction, where it landed or None)}."""
    from blender_take import source_position,SOURCE_TO_BLENDER
    from hits import aim
    scene=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); bpy.context.window.scene=scene; d=json.load(open(file)); E=json.load(open(extras)) if extras else {}; files=Files(local['impacts'],local['source2viewer'],str(local['game'])+'/pak01_dir.vpk'); at=camera_path(scene); t=time.time()
    skip={o.name for n in('First person in the map','Effects','Viewmodel') for c in [bpy.data.collections.get(n)] if c for o in c.all_objects}; found,off=match(scene,d['shots'],E,source_position,SOURCE_TO_BLENDER) if E else ([None]*len(d['shots']),1); B=[]
    for (f,_),b in zip(d['shots'],found):
        M=at(f); B.append(b or dict(frame=f,dir=-(M.to_3x3().col[2]).normalized(),**{'from':M.translation.copy()}))
    print('ONE bullets from the demo',sum(b is not None for b in found),'of',len(B),'picture is',off,'ticks ahead')
    L=[None]*len(B); hurt=[]; decal='materials/decals/%s.vmat'
    if W and W['on'] and W['cs2']:   # who was hit: the player nearest the bullet's line
        import hits; who={x['frame']:x['players'] for x in d['hits']}
        for b in B:
            if b['frame'] in who: a,p=hits.victim(b['from'],b['dir'],who[b['frame']],source_position); v=(p-b['from']).normalized(); hurt.append(dict(frame=b['frame'],at=p-v*8*U,dir=v)); print('ONE player hit at',b['frame'],'%.1f degrees off, %.1f m away'%(a,(p-b['from']).length))
    # which surface each bullet hits is only known later, so all are read; they stay for every later shot
    if B: files.ahead([f'particles/impact_fx/{fx}.vpcf' for fx,_ in KINDS.values()]*bool(Q['on'] and Q['particles'])+['particles/blood_impact/blood_impact_med.vpcf']*bool(hurt),
                      [decal%n for _,p in KINDS.values() for n,_ in p]*bool(Q['on'] and Q['holes'])+[decal%('blood/blood_decals_'+n) for n in BLOOD]*bool(hurt)+[v[0] for v in MARKS.values()]*bool(S['on'] and E.get('marks')),('screen','flash'))
    if (Q['on'] or hurt) and B: L=build(scene,B if Q['on'] else [],Q,files,light_at(local,scene),skip,blood=hurt,W=W) if Q['on'] else (build(scene,[],Q,files,light_at(local,scene),skip,blood=hurt,W=W),L)[1]
    if S['on']: scorch(scene,[dict(kind=m['kind'],frame=m['tick']+off-scene['mvm_demo_in_tick']+1,at=source_position(m['at'])) for m in E.get('marks',[]) if m['tick']+off-scene['mvm_demo_in_tick']<=scene.frame_end],S,files,skip|{o.name for o in bpy.data.collections['Bullet impacts'].objects} if 'Bullet impacts' in bpy.data.collections else skip)
    if X and X['on']:   # blasts, also one that went off just before the clip
        rate=scene.render.fps; boom=[dict(frame=m['tick']+off-scene['mvm_demo_in_tick']+1,at=source_position(m['at'])) for m in E.get('marks',[]) if m['kind']=='he']; boom=[b for b in boom if 1-X['seconds']*rate<b['frame']<=scene.frame_end]
        if boom: import explosion; explosion.add(scene,boom,files,Q,X,light_at(local,scene))
    print('ONE impacts and marks took %.0fs'%(time.time()-t)); return {b['frame']:(b['from'],b['dir'],l) for b,l in zip(B,L)}
