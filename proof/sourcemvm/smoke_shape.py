"""The shape of a smoke cloud. CS2 records which 12-unit cells hold smoke, but only some of them, with gaps. The importer fills the gaps with a round blob
that reaches 4 cells past the smoke, so every cloud becomes the same white dome. Here the cloud is the smallest rounded shape around the recorded cells,
with a soft edge; it follows a wall or a slope as the game's does. Nothing is added further than `reach` cells from recorded smoke, the padding included, so it can't fill the room next door."""
import numpy as np
SIDE=32
_d=np.random.default_rng(1).normal(size=(400,3)); WAYS=np.r_[_d/np.linalg.norm(_d,axis=1,keepdims=True),np.eye(3),-np.eye(3)]
ALL=np.argwhere(np.ones((SIDE,)*3))@WAYS.T; _i=np.arange(SIDE); APART=((_i[:,None]-_i[None])**2).astype(np.float32)
def distance2(a):
    d=np.where(a,0,1e6).astype(np.float32)
    for x in range(3): d=np.moveaxis((np.moveaxis(d,x,-1)[...,None,:]+APART).min(-1),-1,x)
    return d
def blur(a,s):
    k=np.exp(-APART/2/s/s); r=np.exp(-np.arange(-SIDE,SIDE+1)**2/2/s/s).sum(); k/=r
    for x in range(3): a=np.moveaxis(np.moveaxis(a,x,-1)@k,-1,x)
    return a
def shape(a,pad=1.7,soft=1.1,reach=4.7):
    """`a`: recorded cells, true or false. Gives 0 to 1 per cell."""
    P=np.argwhere(a)
    if not len(P): return np.zeros((SIDE,)*3,np.float32)
    inside=(ALL<=(P@WAYS.T).max(0)+pad).all(1).reshape(a.shape)&(distance2(a)<=reach*reach); return np.clip(blur((inside|a).astype(np.float32),soft),0,1).astype(np.float32)
def install(importer,Q):
    """Puts it in place of the importer's own, before an import. `importer`: its blender_take_smoke module."""
    seen={}
    def render_density(bits,seeds=()):
        if bits not in seen:
            if len(seen)>64: seen.clear()
            seen[bits]=shape(np.unpackbits(np.frombuffer(bits,dtype='u1')).reshape((SIDE,)*3).astype(bool),Q['pad'],Q['soft'],Q['reach'])
        return seen[bits]
    importer.render_density=render_density
def sun(scene,smoke,strength,name='Sun on smoke'):
    """CS2 lights smoke with a stronger sun than its walls. Gives the smoke its own copy of the sun and keeps the first one off it. It still shadows the ground."""
    import bpy
    first=max((o for o in scene.objects if o.type=='LIGHT' and o.data.type=='SUN' and not o.hide_render and o.visible_volume_scatter),key=lambda o:o.data.energy,default=None)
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
            p=c+Vector(((i/(n-1)*2-1)*wide,(j/(n-1)*2-1)*wide,.6)); left=far; ok=True
            for _ in range(12):
                hit,q,_n,_i,x,_m=scene.ray_cast(dg,p,up,distance=left)
                if not hit: break
                if not any(k in (x.name+' '+' '.join(k.name for k in x.users_collection)).lower() for k in skip): ok=False; break
                left-=(q-p).length+.01; p=q+up*.01
                if left<=0: break
            free+=ok
    return free/n/n
