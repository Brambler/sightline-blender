"""Muzzle flash with its light, and a flying casing, for every shot of the player's own gun. Timing copied from CS2's picture at 64 fps:
the flash starts on the shot's frame, is brightest 1-3 frames later and is gone after 5; the casing shows from 2 to 8 frames after."""
import bpy,json,math,random
from mathutils import Matrix,Vector,Quaternion,Euler
def key(o,path,values,first,off):
    """Constant steps: one value per frame from `first`, `off` before and after."""
    for f,v in [(max(first-1,0),off),*[(first+i,v) for i,v in enumerate(values)],(first+len(values),off)]:
        t,p=(o,path) if not isinstance(path,tuple) else path; setattr(t,p,v); t.keyframe_insert(p,frame=f)
def flash_material(strength):
    m=bpy.data.materials.new('Muzzle flash'); m.use_nodes=True; n=m.node_tree; n.nodes.clear(); N=lambda t,**k:(lambda x:[setattr(x,a,b) for a,b in k.items()] and x or x)(n.nodes.new(t)); L=n.links.new
    co=N('ShaderNodeTexCoord'); obj=N('ShaderNodeObjectInfo'); ln=N('ShaderNodeVectorMath',operation='LENGTH'); L(co.outputs['Object'],ln.inputs[0])
    nz=N('ShaderNodeTexNoise',noise_dimensions='4D'); nz.inputs['Scale'].default_value=2.6; nz.inputs['Detail'].default_value=5; nz.inputs['Distortion'].default_value=.6; L(co.outputs['Object'],nz.inputs['Vector']); w=N('ShaderNodeMath',operation='MULTIPLY'); w.inputs[1].default_value=97; L(obj.outputs['Random'],w.inputs[0]); L(w.outputs[0],nz.inputs['W'])
    fac=next(o for o in nz.outputs if o.type=='VALUE'); a=N('ShaderNodeMath',operation='MULTIPLY_ADD'); a.inputs[1].default_value=1.5; a.inputs[2].default_value=.25; L(fac,a.inputs[0]); b=N('ShaderNodeMath',operation='SUBTRACT'); L(a.outputs[0],b.inputs[0]); L(ln.outputs['Value'],b.inputs[1])   # 1 in the middle, 0 at a ragged edge
    r=N('ShaderNodeValToRGB'); e=r.color_ramp.elements; e[0].position=.0; e[0].color=(0,0,0,1); e[1].position=1; e[1].color=(1,.78,.33,1)
    for p,c in((.22,(.03,.008,.002,1)),(.48,(.16,.062,.012,1)),(.74,(.55,.29,.06,1))): x=e.new(p); x.color=c
    edge=N('ShaderNodeMapRange'); edge.inputs[1].default_value=1; edge.inputs[2].default_value=.75; L(ln.outputs['Value'],edge.inputs[0]); mu=N('ShaderNodeMath',operation='MULTIPLY'); L(b.outputs[0],mu.inputs[0]); L(edge.outputs[0],mu.inputs[1]); L(mu.outputs[0],r.inputs[0])
    em=N('ShaderNodeEmission'); L(r.outputs[0],em.inputs[0]); s=N('ShaderNodeMath',operation='MULTIPLY'); L(obj.outputs['Color'],s.inputs[0]); s.inputs[1].default_value=strength; L(s.outputs[0],em.inputs[1]); tr=N('ShaderNodeBsdfTransparent'); ad=N('ShaderNodeAddShader'); L(em.outputs[0],ad.inputs[0]); L(tr.outputs[0],ad.inputs[1]); o=N('ShaderNodeOutputMaterial'); L(ad.outputs[0],o.inputs['Surface']); m.cycles.emission_sampling='NONE'; return m
def card():
    me=bpy.data.meshes.new('Muzzle flash'); me.from_pydata([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[],[(0,1,2,3)]); return me
def fade(ld,how):
    """How the lamp fades: Quadratic, Linear or Constant (a Light Falloff node)."""
    ld.use_nodes=True; T=ld.node_tree; e=next(n for n in T.nodes if n.bl_idname=='ShaderNodeEmission'); f=T.nodes.new('ShaderNodeLightFalloff'); f.inputs['Strength'].default_value=1.; T.links.new(f.outputs[how],e.inputs['Strength'])
def casing(kind,Z):
    l,r,n=Z["sizes"].get(kind,Z["default"]); P=[(0,0),(r*.9,0),(r,.0008),(r,.0014),(r*.82,.0018),(r*.82,.0026),(r*.95,.0034)]+([(r*.88,l*.7),(n,l*.82),(n,l),(n*.86,l),(n*.86,l*.8)] if n<r*.9 else [(n,l),(n*.86,l),(n*.86,l*.2)]); k=20; V=[]; F=[]
    for q,z in P: V+=[(q*math.cos(2*math.pi*i/k),q*math.sin(2*math.pi*i/k),z-l/2) for i in range(k)]
    for j in range(len(P)-1): F+=[(j*k+i,j*k+(i+1)%k,(j+1)*k+(i+1)%k,(j+1)*k+i) for i in range(k)]
    me=bpy.data.meshes.new('Casing '+kind); me.from_pydata(V,[],F); me.shade_smooth(); m=bpy.data.materials.new('Brass'); m.use_nodes=True; b=next(x for x in m.node_tree.nodes if x.bl_idname=='ShaderNodeBsdfPrincipled'); b.inputs['Base Color'].default_value=(*Z["color"],1); b.inputs['Metallic'].default_value=1; b.inputs['Roughness'].default_value=.28; me.materials.append(m); return me
def add(file,space,F,G_,Z,local=None,Q=None):
    """`space` is the empty the gun hangs from (one_scene.join), so everything here is written where SourceMVM put the gun. F, G_, Z: settings flash, flash_light, casing."""
    from blender_take import scene_transform,SOURCE_TO_BLENDER
    POWER,SIZE,PATH,size=F['power'],F['grow'],Z['path'],F['size']; d=json.load(open(file)); main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); v=bpy.data.scenes['First-person models']; V=v.camera; N=main.frame_end; col=space.users_collection[0]; mat=flash_material(F['strength']); mesh=card(); mesh.materials.append(mat); cases={}; R=random.Random(F['seed']); LR=random.Random(F['seed']+3); UNIT=.0254
    from one_scene import VIEW; view=lambda f:VIEW[f]
    def new(name,data):
        o=bpy.data.objects.new(name,data); col.objects.link(o); o.parent=space; o.rotation_mode='QUATERNION'; return o
    game=F['on'] and F['cs2']['on'] and local is not None
    if game:
        import flash_fx,impacts,os; files=impacts.Files(os.path.join(str(local['cache']),'impacts'),local['source2viewer'],str(local['game'])+'/pak01_dir.vpk'); turn_=(SOURCE_TO_BLENDER.to_3x3()).to_4x4()
        def muzzle(f): return scene_transform(d['muzzle'][f-1])@turn_ if f<=min(N,len(d['muzzle'])) and d['muzzle'][f-1] else None
        def flat(n,me): o=new(n,me); o.rotation_mode='XYZ'; return o
        flash_fx.add([(f,k) for f,k in d['shots'] if f<=N],muzzle,view,files,Q or {},F['cs2'],flat,main.render.fps); main.cycles.transparent_max_bounces=max(main.cycles.transparent_max_bounces,64)
    for num,(f0,kind) in enumerate(d['shots']):
        POWER=[p*(F['silenced'] if 'silencer' in kind or kind=='mp5sd' else 1) for p in F['power']]
        g={**G_,**G_['guns'].get(kind,{})}; lamp=g['power']; hush=F['silenced'] if 'silencer' in kind or kind=='mp5sd' else 1   # the light on the gun keeps its own time
        FR=[f for f in range(f0,f0+len(POWER)) if f<=N and d['muzzle'][f-1] and (f==f0 or not any(s==f for s,_ in d['shots']))]
        for f in range(f0+1,f0+len(POWER)):   # a new shot takes over from the last
            if f not in FR: FR=[x for x in FR if x<f]; break
        big=F['cards'] if F['on'] and not game else []; O=[new(f'Flash {num} {j}',mesh) for j in range(len(big))]; ld=bpy.data.lights.new(f'Flash light {num}','POINT'); ld.color=g['color']; ld.shadow_soft_size=g['radius']; fade(ld,g['fade']); ld.use_shadow=g['shadow'] or not g['gun_only']; lo=new(f'Flash light {num}',ld); guns=bpy.data.collections.get('First person in the map')
        if g['gun_only'] and guns: lo.light_linking.receiver_collection=guns   # as in CS2: the gun and hands glow, the ground doesn't
        turn=R.random()*6.28; lo_,hi_=(g['at'],g['at']) if g['at'] else flash_fx.lamp(kind,files) if game else ([0]*3,[0]*3); at=Vector([LR.uniform(a,b)*UNIT for a,b in zip(lo_,hi_)])   # CS2 puts the lamp somewhere new for each shot
        for o in O: o.visible_shadow=False; o.visible_diffuse=False
        for i,f in enumerate(FR):
            m=scene_transform(d['muzzle'][f-1]); p=m.translation; fw=(m.to_quaternion()@(SOURCE_TO_BLENDER.to_3x3()@Vector((1,0,0)))).normalized(); C,_=view(f); face=C.to_quaternion()
            for o,(ahead,s) in zip(O,big):
                q=size*s*SIZE[f-f0]; o.location=p+fw*size*ahead*SIZE[f-f0]; o.rotation_quaternion=face@Quaternion((0,0,1),turn+ahead); o.scale=(q,q,q); o.color=(*[POWER[f-f0]]*3,1)
                for x in('location','rotation_quaternion','scale','color'): o.keyframe_insert(x,frame=f)
            lo.location=m@(SOURCE_TO_BLENDER.to_3x3()@at); lo.keyframe_insert('location',frame=f)
        for o in(*O,lo): key(o,'hide_render',[False]*len(FR),f0,True)
        key(lo,(ld,'energy'),[g['on']*g['watts']*lamp[f-f0]*hush if f-f0<len(lamp) else 0. for f in FR],f0,0.)
        if Z['on'] and not any(k in kind for k in Z['none']):
            c=new(f'Casing {num}',cases.get(kind) or cases.setdefault(kind,casing(kind,Z))); ax=Vector((R.uniform(-1,1),R.uniform(-1,1),R.uniform(-.4,.4))).normalized(); base=Euler((R.uniform(-.2,.2),math.pi/2,R.uniform(-.2,.2))).to_quaternion(); G=[f for f in range(f0+Z['delay'],f0+Z['delay']+len(PATH)) if f<=N]
            soon=num and d['shots'][num-1][1]==kind and f0-d['shots'][num-1][0]<=Z['burst']*main.render.fps; way=Z['later'][kind] if soon and kind in Z['later'] else PATH; wide=1+(R.uniform(-1,1)*Z['vary'] if way is not PATH else 0)
            for i,f in enumerate(G):
                C,k=view(f); z=Z['distance']+Z['drift']*i; x,y=way[min(i,len(way)-1)]; x=way[0][0]+(x-way[0][0])*wide; asp=main.render.resolution_y/main.render.resolution_x; c.location=C@Vector(((2*x-1)*k*z,(1-2*y)*k*asp*z,-z)); c.rotation_quaternion=C.to_quaternion()@Quaternion(ax,Z["spin"]*i)@base; c.keyframe_insert('location',frame=f); c.keyframe_insert('rotation_quaternion',frame=f)
            if G: key(c,'hide_render',[False]*len(G),G[0],True)
    print('ONE shots',len(d['shots']),'flash',F['on'],'light',G_['on'],'casing',Z['on'])
