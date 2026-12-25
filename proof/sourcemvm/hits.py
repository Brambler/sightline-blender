"""Tracers and blood for the player's own shots, timed like CS2's picture: a thin streak on the shot's frame, faint on the next, and a red
mist that grows where a player was hit while dark drops fly on and fall. Where a shot landed is not in the recording: a hit goes to the
player nearest the aim, a miss to whatever the middle of the picture shows (spread and recoil are left out)."""
import bpy,json,math,random
from mathutils import Vector,Quaternion
U=.0254
def aim(cam): m=cam.matrix_world; return m.translation.copy(),(m.to_quaternion()@Vector((0,0,-1))).normalized()
def victim(eye,d,players,pos):
    best=None
    for p in players:
        foot=pos(p); t=max((foot+Vector((0,0,48*U))-eye).dot(d),.1); q=eye+d*t; z=min(max(q.z-foot.z,12*U),54*U); h=Vector((foot.x,foot.y,foot.z+z)); off=q-h; off.z=0; h+=off*min(1,10*U/max(off.length,1e-6)); ang=math.degrees(d.angle(h-eye)); best=min(best or (999,None),(ang,h),key=lambda x:x[0])
    return best
def glow(name,color,strength):
    m=bpy.data.materials.new(name); m.use_nodes=True; n=m.node_tree; n.nodes.clear(); o=n.nodes.new('ShaderNodeObjectInfo'); e=n.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value=(*color,1); e.inputs[1].default_value=strength; t=n.nodes.new('ShaderNodeBsdfTransparent'); x=n.nodes.new('ShaderNodeMixShader'); c=n.nodes.new('ShaderNodeOutputMaterial')
    n.links.new(o.outputs['Color'],x.inputs[0]); n.links.new(t.outputs[0],x.inputs[1]); n.links.new(e.outputs[0],x.inputs[2]); n.links.new(x.outputs[0],c.inputs['Surface']); m.cycles.emission_sampling='NONE'; return m
def mist(color):
    m=bpy.data.materials.new('Blood mist'); m.use_nodes=True; n=m.node_tree; n.nodes.clear(); N=n.nodes.new; L=n.links.new; co=N('ShaderNodeTexCoord'); ob=N('ShaderNodeObjectInfo'); ln=N('ShaderNodeVectorMath'); ln.operation='LENGTH'; L(co.outputs['Object'],ln.inputs[0])
    nz=N('ShaderNodeTexNoise'); nz.noise_dimensions='4D'; nz.inputs['Scale'].default_value=3.4; nz.inputs['Detail'].default_value=9; nz.inputs['Roughness'].default_value=.72; w=N('ShaderNodeMath'); w.operation='MULTIPLY'; w.inputs[1].default_value=61; L(ob.outputs['Random'],w.inputs[0]); L(w.outputs[0],nz.inputs['W']); L(co.outputs['Object'],nz.inputs['Vector'])
    a=N('ShaderNodeMath'); a.operation='MULTIPLY_ADD'; a.inputs[1].default_value=2.2; a.inputs[2].default_value=-.25; L(next(o for o in nz.outputs if o.type=='VALUE'),a.inputs[0]); s=N('ShaderNodeMath'); s.operation='SUBTRACT'; s.use_clamp=True; L(a.outputs[0],s.inputs[0]); L(ln.outputs['Value'],s.inputs[1]); k=N('ShaderNodeMath'); k.operation='MULTIPLY'; k.use_clamp=True; L(s.outputs[0],k.inputs[0]); L(ob.outputs['Color'],k.inputs[1])
    d=N('ShaderNodeBsdfDiffuse'); d.inputs[0].default_value=(*color,1); g=N('ShaderNodeBsdfTranslucent'); g.inputs[0].default_value=(*color,1); mx=N('ShaderNodeMixShader'); L(d.outputs[0],mx.inputs[1]); L(g.outputs[0],mx.inputs[2]); t=N('ShaderNodeBsdfTransparent'); x=N('ShaderNodeMixShader'); L(k.outputs[0],x.inputs[0]); L(t.outputs[0],x.inputs[1]); L(mx.outputs[0],x.inputs[2]); o=N('ShaderNodeOutputMaterial'); L(x.outputs[0],o.inputs['Surface']); return m
def show(o,frames):
    for f,v in [(max(frames[0]-1,0),True),(frames[0],False),(frames[-1]+1,True)]: o.hide_render=v; o.keyframe_insert('hide_render',frame=f)
def others(bullets,T,main,mesh,new,off,seed=9):
    """The other players' tracers. The demo has where each shot started, its direction and how far it may miss, but not where it went. streaks.py reads
    that from the recording's own picture; without it the miss is drawn at random. CS2 shows other players a little late (T['late'] frames). The streak flies at T['others_speed'], so one from far off shows on two frames: a stretch at the shooter, then the rest past the camera."""
    from blender_take import source_position,SOURCE_TO_BLENDER
    R=random.Random(seed); t0=main.get('mvm_demo_in_tick',0); n=0
    mine={o.name for k in('First person in the map','Gun','Effects','Viewmodel') for c in [bpy.data.collections.get(k)] if c for o in c.all_objects}
    def end(o,d):
        dg=bpy.context.evaluated_depsgraph_get(); q=o
        for _ in range(12):   # through our own gun, hands and effects
            ok,p,_n,_i,ob,_m=main.ray_cast(dg,q,d)
            if not ok: return o+d*60
            if ob.name not in mine: return p
            q=p+d*.02
        return o+d*60
    for i,b in enumerate(bullets):
        f=b['packet_tick']+off-t0+1; a,y=[math.radians(x) for x in b['angles'][:2]]; m,w=R.random()*b.get('spread',.01),R.random()*math.tau
        late=b['late']-off if 'late' in b else T['late']   # streaks.py counts from the demo's tick; f already has the clip's own offset
        if f<1 or f+late>main.frame_end or 'miss' in b and not b['miss']: continue   # miss None: CS2's picture shows no streak for it (streaks.py)
        main.frame_set(f); o=source_position(b['origin']); eye=main.camera.matrix_world.translation
        if (o-eye).length<40*U: continue   # the watched player's own
        if b.get('miss'): m,w=b['miss']   # read from the recording's picture (streaks.py)
        d=(SOURCE_TO_BLENDER.to_3x3()@Vector((math.cos(a)*math.cos(y),math.cos(a)*math.sin(y),-math.sin(a)))).normalized(); s=d.cross(Vector((0,0,1))).normalized(); d=(d+s*m*math.cos(w)+s.cross(d)*m*math.sin(w)).normalized()
        st=o+d*30*U-Vector((0,0,6*U)); v=end(st,d)-st; G=[(f+late+j,(a_,b_,T['others_strength'])) for j,(a_,b_) in enumerate(flight(v.length,T['others_speed']*U/main.render.fps,T['others_first'],T['others_trail'])) if f+late+j<=main.frame_end]; h=new(f'Tracer of others {i}',mesh); h.visible_shadow=False
        if not G: continue
        for x,(u0,u1,al) in G:
            h.location=st+v*u0; h.rotation_quaternion=v.to_track_quat('Z','Y'); h.scale=(T['others_radius'],T['others_radius'],v.length*(u1-u0)); h.color=(al,al,al,1); [h.keyframe_insert(k,frame=x) for k in('location','rotation_quaternion','scale','color')]
        show(h,[x for x,_ in G]); n+=1
    print('ONE tracers of others',n)
def flight(length,step,first,trail):
    """Where a streak is on its way in each frame: (tail, head) as shares of `length`. step: metres a frame, first: frames flown when it first shows, trail: its length in metres by frame, the last one kept."""
    out=[]
    for j in range(60):
        head=(first+j)*step; tail=max(0.,head-trail[min(j,len(trail)-1)])
        if tail>=length: break
        out.append((tail/length,min(1.,head/length)))
    return out or [(0.,1.)]   # one that lands sooner still shows once
def add(file,space,T,B,landed=None,extras=None):
    """landed: {frame: (eye, direction, point or None)} from impacts.add."""
    from blender_take import scene_transform,source_position
    d=json.load(open(file)); main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); cam=main.camera; N=main.frame_end; R=random.Random(B['seed']); col=bpy.data.collections.new('Tracers and blood'); (main.collection.children.get('Effects') or main.collection).children.link(col); hit={x['frame']:x for x in d['hits']}
    tr=glow('Tracer',T['color'],T['strength']); red=mist(B['color']); drop=bpy.data.materials.new('Blood drop'); drop.use_nodes=True; b=next(x for x in drop.node_tree.nodes if x.bl_idname=='ShaderNodeBsdfPrincipled'); b.inputs['Base Color'].default_value=(*[c*.35 for c in B['color']],1); b.inputs['Roughness'].default_value=.25
    me=bpy.data.meshes.new('Tracer'); k=6; me.from_pydata([(math.cos(i*math.tau/k)*w,math.sin(i*math.tau/k)*w,z) for z,w in((0,T['taper']),(1,1)) for i in range(k)],[],[(i,(i+1)%k,k+(i+1)%k,k+i) for i in range(k)]); me.materials.append(tr)
    cd=bpy.data.meshes.new('Blood mist'); cd.from_pydata([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[],[(0,1,2,3)]); cd.materials.append(red); import bmesh; bm=bmesh.new(); bmesh.ops.create_icosphere(bm,subdivisions=1,radius=1); dm=bpy.data.meshes.new('Blood drop'); bm.to_mesh(dm); bm.free(); dm.materials.append(drop); dm.shade_smooth()
    def new(n,data): o=bpy.data.objects.new(n,data); col.objects.link(o); o.rotation_mode='QUATERNION'; return o
    count=[0,0]
    for num,(f,_) in enumerate(d['shots']):
        main.frame_set(f); eye,dr=aim(cam); h=hit.get(f); real=(landed or {}).get(f)
        if real: eye,dr=real[:2]
        if h: ang,end=victim(eye,dr,h['players'],source_position); end=end-dr*B['front']*U; print('ONE hit at',f,'%.1f degrees from the aim, %.1f m away'%(ang,(end-eye).length))
        elif real and real[2]: end=real[2]
        else:
            ok,p,*_=main.ray_cast(bpy.context.evaluated_depsgraph_get(),eye+dr*1.5,dr); end=p if ok else eye+dr*60
        if T['on'] and d['muzzle'][f-1]:
            st=space.matrix_world@scene_transform(d['muzzle'][f-1]).translation; v=end-st; o=new(f'Tracer {num}',me); o.visible_shadow=False; F=[x for x in range(f,f+len(T['parts'])) if x<=N]
            for x,(a,z,al) in zip(F,T['parts']):
                o.location=st+v*a; o.rotation_quaternion=v.to_track_quat('Z','Y'); o.scale=(T['radius'],T['radius'],v.length*(z-a)); o.color=(al,al,al,1); [o.keyframe_insert(q,frame=x) for q in('location','rotation_quaternion','scale','color')]
            show(o,F); count[0]+=1
        if h and B['on'] and not (B['cs2'] and landed is not None):
            n=B['frames']; F=[x for x in range(f,f+n) if x<=N]; side=dr.cross(Vector((0,0,1))).normalized(); up=side.cross(dr); o=new(f'Blood mist {num}',cd); o.visible_shadow=False; turn=R.random()*6.28
            for x in F:
                u=(x-f)/max(n-1,1); main.frame_set(x); r=B['size']*(.45+.55*min(1,(u*2.2))**.5); al=B['density']*(1 if u<.45 else (1-u)/.55); o.location=end+dr*(.10*u); o.rotation_quaternion=cam.matrix_world.to_quaternion()@Quaternion((0,0,1),turn); o.scale=(r,r,r); o.color=(al,al,al,1); [o.keyframe_insert(q,frame=x) for q in('location','rotation_quaternion','scale','color')]
            show(o,F); G=[x for x in range(f+1,f+1+B['drop_frames']) if x<=N]
            for j in range(B['drops']):
                o=new(f'Blood drop {num} {j}',dm); v=dr*R.uniform(.3,2.6)+side*R.gauss(0,.8)+up*R.uniform(-.4,1.6); s=B['drop_size']*R.uniform(.35,1.3)
                for x in G: t=(x-f)/main.render.fps; vt=v+Vector((0,0,-9.8*t)); o.location=end+v*t+Vector((0,0,-4.9*t*t)); o.rotation_quaternion=vt.to_track_quat('Z','Y'); o.scale=(s*.7,s*.7,s*1.8); [o.keyframe_insert(q,frame=x) for q in('location','rotation_quaternion','scale')]
                if G: show(o,G)
            count[1]+=1
    if T['on'] and T['others'] and extras:
        rod=me.copy(); rod.name='Tracer of others'
        for v in rod.vertices: r_=math.hypot(v.co.x,v.co.y); v.co.x/=r_; v.co.y/=r_
        others(json.load(open(extras)).get('bullets',[]),T,main,rod,new,main.get('ticks_ahead',T['ticks_ahead']))
    print('ONE tracers',count[0],'blood',count[1])
