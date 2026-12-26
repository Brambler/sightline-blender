"""The shape of a smoke cloud. CS2's recording doesn't hold the smoke itself: it holds the map around it. The space is a cube of 32 cells a side, 12 units each,
sent in blocks of 4x4x4 as the smoke reaches them, and the bits in a block are its SOLID cells (floor, walls, roof). The importer reads those bits as the
cloud's skin, so it drew a dome around pieces of floor and wall. Here the smoke spreads from the middle through the open cells of the blocks that were sent,
as far as `reach` cells along the way, where a cell up or down counts as `flat` cells, and `pad` cells further as a soft rim. Walls stop it."""
import heapq,math,struct
import numpy as np
SIDE=32
_i=np.arange(SIDE); APART=((_i[:,None]-_i[None])**2).astype(np.float32); FULL=(1<<64)-1
def _morton(w): return [tuple(sum(((i>>(3*b+a))&1)<<b for b in range(w.bit_length()-1)) for a in range(3)) for i in range(w**3)]
BLOCKS,CELLS=_morton(8),_morton(4)
STEPS=[(a,b,c) for a in(-1,0,1) for b in(-1,0,1) for c in(-1,0,1) if a or b or c]
def blur(a,s):
    k=np.exp(-APART/2/s/s); r=np.exp(-np.arange(-SIDE,SIDE+1)**2/2/s/s).sum(); k/=r
    for x in range(3): a=np.moveaxis(np.moveaxis(a,x,-1)@k,-1,x)
    return a
def read(raw):
    """The recorded bytes to (solid cells, cells of the blocks that were sent, where the smoke starts), cells as [z,y,x]. Raises ValueError if they aren't what we know."""
    solid=np.zeros((SIDE,)*3,bool); sent=solid.copy(); seeds=[]; at=0; last=-1
    while at<len(raw):
        if at+4>len(raw): raise ValueError('smoke: cut off')
        number,size=struct.unpack_from('<HH',raw,at); p=raw[at+4:at+4+size]; at+=4+size
        if size<3 or len(p)!=size or number<=last or p[1] not in(0,2,3): raise ValueError('smoke: unknown record')
        last=number
        if p[1]==0: continue
        k=2
        if p[1]==3: k=3+8*p[2]; seeds=[tuple(p[i:i+3]) for i in range(3,k,8)]; solid[:]=sent[:]=False
        if k+3>size or k+3+10*struct.unpack_from('<H',p,k)[0]!=size or any(max(q)>=SIDE for q in seeds): raise ValueError('smoke: unknown record')
        for block,bits in struct.iter_unpack('<HQ',p[k+2:-1]):
            if block>=len(BLOCKS): raise ValueError('smoke: block outside the cube')
            x,y,z=(4*c for c in BLOCKS[block]); sent[z:z+4,y:y+4,x:x+4]=True; solid[z:z+4,y:y+4,x:x+4]=False
            for i,(u,v,w) in enumerate(CELLS):
                if bits>>i&1: solid[z+w,y+v,x+u]=True
    return solid,sent,seeds
def spread(open_,start,flat=1.,far=np.inf):
    """How long the way is from the start cells {cell: length so far} through open cells, never cutting a corner. Infinite where none leads."""
    d=np.full(open_.shape,np.inf); Q=[]
    for q,l in start.items():
        if open_[q]: d[q]=l; Q.append((l,q))
    heapq.heapify(Q); S=[(a,b,c,((a*flat)**2+b*b+c*c)**.5) for a,b,c in STEPS]
    while Q:
        e,(z,y,x)=heapq.heappop(Q)
        if e>d[z,y,x]: continue
        for a,b,c,l in S:
            q=(z+a,y+b,x+c); n=e+l
            if n>far or min(q)<0 or max(q)>=SIDE or n>=d[q] or not open_[q]: continue
            if a and b and not(open_[z+a,y,x] or open_[z,y+b,x]) or a and c and not(open_[z+a,y,x] or open_[z,y,x+c]) or b and c and not(open_[z,y+b,x] or open_[z,y,x+c]): continue
            d[q]=n; heapq.heappush(Q,(n,q))
    return d
def shape(solid,sent,seeds=(),flat=1.7,reach=16.,pad=2.,soft=1.1):
    """Gives (smoke cells, density 0 to 1 per cell)."""
    m=(SIDE-1)/2; off=lambda q:(((q[0]-m)*flat)**2+(q[1]-m)**2+(q[2]-m)**2)**.5; o=sent&~solid; c=[q for q in np.ndindex(2,2,2)]; start={tuple(15+v for v in q):off([15+v for v in q]) for q in c}
    if not any(o[q] for q in start): start={(z,y,x):off((z,y,x)) for x,y,z in seeds}
    core=spread(o,start,flat,reach)<=reach
    if not core.any(): return core,np.zeros(core.shape,np.float32)
    rim=spread(~solid,{tuple(q):0. for q in np.argwhere(core)},1.,pad+2); s=rim<=pad; w=~solid
    d=np.clip(blur(s.astype(np.float32),soft)/np.maximum(blur(w.astype(np.float32),soft),.15),0,1)   # by the open share, so it is as thick at a wall or the floor as elsewhere
    by=s.copy()
    for a in range(3): by|=np.roll(s,1,a)|np.roll(s,-1,a)
    d[np.where(w,rim>pad+2,~by)]=0; return s,d.astype(np.float32)
WIDER=8   # steps from the ball to the whole cloud
def opening(age,Q):
    """How far a cloud has come `age` seconds after the demo marks its start, as a place on its way through the sizes of `size`; None while there is nothing to see
    yet, inf once it is whole. Measured in one of CS2's own pictures of a cloud behind a door: the first puff after half a second, a ball up to the ceiling a third of
    a second later, then slowly sideways."""
    G=Q['opens']; t=age-G['wait']; n=min(G['ball'],Q['reach'])
    if t<=0: return None
    if t>=G['wide'][1]: return math.inf
    k=max((t-G['wide'][0])/(G['wide'][1]-G['wide'][0]),0); return n*(1-math.exp(-t/G['rise'])) if k==0 else n+WIDER*k*k*(3-2*k)
def size(i,Q):
    """(reach, flat) at whole step i: balls one cell bigger each time, then from the last ball to the whole cloud."""
    n=min(Q['opens']['ball'],Q['reach']); k=min(max(i-math.ceil(n),0)/WIDER,1); return (min(i,n),1.) if i<math.ceil(n) else (n+(Q['reach']-n)*k,1+(Q['flat']-1)*k)
def install(importer,Q,rate=64.):
    """Puts it in place of the importer's own reading and shape, before an import. `importer`: its blender_take_smoke module."""
    seen={}
    def journal_density(raw,with_seeds=False):
        solid,sent,seeds=read(raw); s,d=shape(solid,sent,seeds,Q['flat'],Q['reach'],Q['pad'],Q['soft']); seen[np.packbits(s).tobytes()]=d; return (s.astype(np.float32),tuple(seeds)) if with_seeds else s.astype(np.float32)
    def render_density(bits,seeds=()):
        if bits not in seen: seen[bits]=np.clip(blur(np.unpackbits(np.frombuffer(bits,dtype='u1')).reshape((SIDE,)*3).astype(np.float32),Q['soft']),0,1)
        return seen[bits]
    importer.journal_density,importer.render_density=journal_density,render_density; tracks=importer.journal_tracks
    def journal_tracks(file,ticks):
        import base64,json
        from clock import starts
        slots=tracks(file,ticks); J=json.loads(file.read_text(encoding='utf-8-sig'))['frames']; began={}; done={}; popped=starts(file.with_name('scene.jsonl'),'smokegrenade_detonate',J[0]['tick']+rate) if J else {}
        for x in J:
            for c in x['clouds']: began.setdefault(c['id'],x['tick'])
        for i in began:   # the journal's first row is its first cloud's, new or not: the recording's own event says when that one went off. Without one it was there before the recording began
            if began[i]<=J[0]['tick']: began[i]=popped.get(i.split('-')[0])
        def step(c,i):   # one size of this cloud
            k=(c['raw'],i)
            if k not in done: a,b,seeds=read(base64.b64decode(c['raw'],validate=True)); r,flat=size(i,Q); done[k]=shape(a,b,seeds,flat,r,Q['pad'],Q['soft'])[1]
            return done[k]
        for i,frames in slots.items():
            if not Q['opens']['on'] or began.get(i) is None: continue
            for f in sorted(frames):
                o=opening((ticks[f-1]-began[i])/rate,Q); c=frames[f]
                if o is None: del frames[f]; continue
                if o==math.inf: continue
                n=math.floor(o); d=step(c,n)*(1-o+n)+step(c,n+1)*(o-n); k=np.round(d*255).astype(np.uint8).tobytes(); seen[k]=d; frames[f]=dict(c,density=k)   # between two sizes, so it grows without jumps
        for i in [i for i,frames in slots.items() if not frames]: del slots[i]   # it opens after the last frame
        return slots
    importer.journal_tracks=journal_tracks
ROOM='Room light on smoke'
def sun(scene,smoke,strength,name='Sun on smoke'):
    """CS2 lights smoke with a stronger sun than its walls. Gives the smoke its own copy of the sun and keeps the first one off it. It still shadows the ground."""
    import bpy
    first=max((o for o in scene.objects if o.type=='LIGHT' and o.data.type=='SUN' and not o.hide_render and o.visible_volume_scatter and not o.name.startswith(ROOM)),key=lambda o:o.data.energy,default=None)
    if first is None or not smoke or strength==1 or name in bpy.data.objects: return 0
    o=first.copy(); o.data=first.data.copy(); o.name=o.data.name=name; o.data.energy*=strength; first.users_collection[0].objects.link(o)
    c=bpy.data.collections.new(name); [c.objects.link(x) for x in smoke]
    for l in c.collection_objects: l.light_linking.link_state='INCLUDE'
    o.light_linking.receiver_collection=c; r=first.light_linking.receiver_collection
    if r is None: r=first.light_linking.receiver_collection=bpy.data.collections.new('Sun, all but smoke')
    for x in smoke:
        if x.name not in r.objects: r.objects.link(x)
    for x,l in zip(r.objects,r.collection_objects):
        if x in smoke: l.light_linking.link_state='EXCLUDE'
    return len(smoke)
def room_light(scene,o,near,Q,name=ROOM):
    """The daylight's glow and sun don't reach a cloud under a roof, and it would be black. It gets a soft light from the ceiling instead, as
    strong and as warm as CS2's stored light there; the cloud alone gets it and shadows itself, which gives it its puffs."""
    import bpy
    k=max(near); l=bpy.data.lights.new(name,'SUN'); l.energy=Q['light']*k; l.angle=np.radians(Q['wide']); l.color=[x/k for x in near]
    x=bpy.data.objects.new(name,l); scene.collection.objects.link(x); c=bpy.data.collections.new(name); c.objects.link(o)
    x.light_linking.receiver_collection=x.light_linking.blocker_collection=c; return x
def light_here(o,scene,cube,Q):
    """What CS2's stored light does to a cloud's own colours here, red green blue: 1 1 1 in the daylight they were measured in, warm and dimmer in a lamp-lit room.
    `cube`: a point in metres to six colours. Gives (the light it gives off, the light it passes on)."""
    if cube is None or not Q['local']: return (1.,)*3,(1.,)*3
    f0=scene.frame_current; at=[]
    for f in range(scene.frame_start,scene.frame_end+1,max(1,(scene.frame_end-scene.frame_start)//16)):
        scene.frame_set(f)
        if not o.hide_render: at.append(o.matrix_world.translation.copy())
    scene.frame_set(f0)
    if not at: return (1.,)*3,(1.,)*3
    p=at[len(at)//2]; p.z+=.9; c=cube(p); m=[sum(x[i] for x in c)/6 for i in range(3)]
    if len({tuple(x) for x in c})==1: return (1.,)*3,(1.,)*3   # no stored light there
    k=[max(a/b,.02)**Q['local'] for a,b in zip(m,Q['daylight'])]; return tuple(k),tuple(x/max(k) for x in k)
def pocket(m,camera,near):
    """Inside a cloud CS2 still shows the player's own gun. Thins the smoke from near[1] metres to nothing at near[0] metres from the camera. True if it did."""
    T=m.node_tree; v=next((n for n in T.nodes if n.bl_idname=='ShaderNodeVolumePrincipled'),None)
    if v is None or not v.inputs['Density'].is_linked: return False
    N,L=T.nodes.new,T.links.new; c=N('ShaderNodeTexCoord'); c.object=camera; d=N('ShaderNodeVectorMath'); d.operation='LENGTH'; L(c.outputs['Object'],d.inputs[0])
    r=N('ShaderNodeMapRange'); r.interpolation_type='SMOOTHSTEP'; r.label='Clear round the camera'; r.inputs[1].default_value,r.inputs[2].default_value=near; L(d.outputs['Value'],r.inputs[0])
    for k in('Density','Emission Strength'):   # its glow too: Blender doesn't thin that with the smoke, and it would add up to white
        i=v.inputs[k]; x=N('ShaderNodeMath'); x.operation='MULTIPLY'; x.inputs[0].default_value=i.default_value
        if i.is_linked: L(i.links[0].from_socket,x.inputs[0])
        L(r.outputs[0],x.inputs[1]); L(x.outputs[0],i)
    return True
LUM=(.2126,.7152,.0722)
def near_at(cube,Q):
    """CS2's stored light just above a point in metres, against daylight's: red, green, blue. 1 1 1 where it holds none."""
    def near(p):
        c=cube((p[0],p[1],p[2]+.9)); return [1.]*3 if len({tuple(x) for x in c})==1 else [float(sum(x[i] for x in c))/6/d for i,d in enumerate(Q['daylight'])]
    return near
def lamplit(near):
    """0 in daylight, 1 in a room: there the stored light, against daylight's, is dimmer or, right under a lamp, still much warmer."""
    s=min(max((.85-sum(a*b for a,b in zip(near,LUM)))/.2,(.85-near[2]/max(near[0],1e-6))/.2,0),1); return s*s*(3-2*s)
def indoors(team,near,Q):
    """In lamplight CS2's cloud shows its team's colour, bluish or sandy, in the colour of the light there; daylight hides it. (how much this counts: 0 in
    daylight, 1 in a room, the colour at a brightness of 1). team: the recorded colour. near: what light_here says."""
    if not Q['team']: return 0.,(1.,)*3
    v=[max(t*n*d,1e-4)**Q['team'] for t,n,d in zip(team,near,Q['daylight'])]; k=sum(a*b for a,b in zip(v,LUM)); return lamplit(near),tuple(x/k for x in v)
def open_sky(scene,o,wide=1.5,n=5,far=300.,skip=('sky','smoke','effect','decal','overlay','volume','fire','flash')):
    """0 to 1: how much of the sky is free above this cloud, so one indoors doesn't get a sunlit white top. Looks at where the cloud is when it is thickest, halfway its time."""
    import bpy
    from mathutils import Vector
    f0=scene.frame_current; at=[]
    for f in range(scene.frame_start,scene.frame_end+1,max(1,(scene.frame_end-scene.frame_start)//16)):
        scene.frame_set(f)
        if not o.hide_render: at.append(o.matrix_world.translation.copy())
    scene.frame_set(f0)
    if not at: return 1.
    c=at[len(at)//2]; dg=bpy.context.evaluated_depsgraph_get(); free=0; up=Vector((0,0,1))
    for i in range(n):
        for j in range(n):
            p=c+Vector(((i/(n-1)*2-1)*wide,(j/(n-1)*2-1)*wide,.6)); left=far; ok=False
            for _ in range(1000):   # a fire below or a blast is hundreds of cards
                hit,q,_n,_i,x,_m=scene.ray_cast(dg,p,up,distance=left)
                if not hit: ok=True; break
                if not any(k in (x.name+' '+' '.join(k.name for k in x.users_collection)).lower() for k in skip): break
                left-=(q-p).length+.01; p=q+up*.01
                if left<=0: ok=True; break
            free+=ok
    return free/n/n
