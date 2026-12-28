"""A grenade's blast from CS2's own particle files: fireball, smoke, embers, streaks and bits."""
import bpy,math,random
import impacts,fx_sim as F
from fire import cooling,halo
U=.0254
GLOW=3.6   # metres round the blast
SKIP=('decal','distort','_light','flash_ana','rope','sparktrails','smoketrails','debris.')
def thin(age,when):
    """How much of a blast's smoke is left after `age` seconds."""
    a,b=when; return min(max((b-age)/(b-a),0),1)**1.4
def hot(age,much):
    """How many times brighter the fire is right after the bang: white-hot, orange after .2 s, the files' own from .4 s. The hotter, the yellower."""
    return 1+much*math.exp(-age/.09)
def seen(scene,eye,at,r=.9,n=14):
    """How much of a ball round `at` the camera sees now, 0 to 1."""
    dg=bpy.context.evaluated_depsgraph_get(); free=0
    for i in range(n):
        z=1-(i+.5)/n; w=math.sqrt(1-z*z); q=at+r*impacts.Vector((w*math.cos(2.4*i),w*math.sin(2.4*i),z)); d=q-eye; l=d.length; h=impacts.first_hit(scene,dg,eye,d.normalized(),(),far=l); free+=not h
    return free/n
def bloom(scene,b,eye,age,much):
    """The wide glow CS2's bloom leaves round a bright blast. It spills over what stands before it, so it hangs close to the camera, as strong as the part of the
    fireball the camera sees: nothing shines through a wall."""
    g=much*min(1,age/.03)*math.exp(-max(age-.06,0)/.14)
    if g<.01: return []
    at=impacts.Vector(b['at']); d=at-eye; share=seen(scene,eye,at); size=min(max(GLOW/max(d.length,.1),.12),.8)
    return [halo([v/U for v in eye+d.normalized()*.5],.5*size/U,(1.,.86,.5),min(1,g*share))] if share else []
def reach(L,far,walls):
    """The file's light ends 160 units away and casts no shadow (m_bCastShadows is off unless a file says so), so in CS2 it shows on the near side of a thin wall.
    It is also far more even than a real one: the surfaces 3 m away glow nearly as strongly as those beside it. Its strength is that of a real light 1 m away."""
    L.use_shadow=walls; L.use_nodes=True; T=L.node_tree; N=T.nodes; e=next(n for n in N if n.type=='EMISSION'); p=N.new('ShaderNodeLightPath')
    def do(op,a,b):
        m=N.new('ShaderNodeMath'); m.operation=op
        for i,v in enumerate((a,b)):
            if isinstance(v,float): m.inputs[i].default_value=v
            else: T.links.new(v,m.inputs[i])
        return m.outputs[0]
    d=p.outputs['Ray Length']; T.links.new(do('MULTIPLY',do('POWER',d,2.),do('MAXIMUM',do('SUBTRACT',1.,do('POWER',do('DIVIDE',d,far),2.)),0.)),e.inputs['Strength'])
def light_up(scene,col,b,watts,color,last,dt,far=160*U,walls=False):
    """The bang lights the room for a moment, 15 units above it as in the file's own light: full for the first quarter, then down to nothing, quickly at first as in CS2's picture."""
    if b['frame']+last/dt<1: return
    L=bpy.data.lights.new('Explosion light','POINT'); L.color=color; L.shadow_soft_size=.35; reach(L,far,walls); o=bpy.data.objects.new(L.name,L); o.location=impacts.Vector(b['at'])+impacts.Vector((0,0,15*U)); col.objects.link(o); o.visible_camera=False
    n=math.ceil(last/dt); K=[(b['frame']-1,0.)]+[(b['frame']+i,watts*min(1,max(1-i/n,0)/.75)**2) for i in range(n+1)]
    for f,e in K: L.energy=e; L.keyframe_insert('energy',frame=f); o.hide_render=e<=0; o.keyframe_insert('hide_render',frame=f)
def add(scene,blasts,files,Q,E,light=None,slow=1.):
    """blasts: [{frame, at (metres)}]. E: settings explosion."""
    at=impacts.camera_path(scene); R=random.Random(E['seed']); dt=1/scene.render.fps/slow; N=scene.frame_end; col=bpy.data.collections.new('Explosions'); (scene.collection.children.get('Effects') or scene.collection).children.link(col); mats={}; n=most=0
    files.ahead(['particles/explosions_fx/explosion_hegrenade.vpcf'],skip=SKIP)
    names=[f for f in files.tree('particles/explosions_fx/explosion_hegrenade.vpcf') if not any(k in f for k in SKIP)]; steps=max(1,math.ceil(dt*240)); live=[]
    for b in blasts: live.append((b['frame'],[F.Burst(files.read(f),[x/U for x in b['at']],[0,0,1],[0,0,1],R,{0:((1,0,0),(0,1,0),(0,0,1))},True) for f in names],[tuple(c) for c in light(impacts.Vector(b['at'])+impacts.Vector((0,0,.5)))] if light else [(.35,)*3]*6))
    solid=impacts.Solid(scene,[b['at'] for b in blasts],E['reach']) if E['soft'] and blasts else None
    if solid: solid.GRID=8; solid.WIDEN=.5   # both as in CS2's shader for cards that don't blend their pictures
    for _,B,_ in live:
        for b in B: b.wisps=True
    for b in blasts if E['light'] else []: light_up(scene,col,b,E['light'],E['light_color'],E['light_seconds'],dt,walls=E['light_walls'])
    for f in range(min((x[0] for x in live),default=N+1),N+1):
        S=[]
        for f0,B,cube in live:
            if f<f0 or f>f0+E['seconds']/dt: continue
            for b,name in zip(B,names):
                for _ in range(steps): b.step(dt*(.5 if f==f0 else 1)/steps)
                heat=cooling((f-f0)*dt,dict(cools=E['cools'],gone=[1e6,2e6]))[0] if E['cools'] and '_smoke_' in name else 1.; H=hot((f-f0)*dt,E['hot']) if '_smoke_' in name else 1.; left=thin((f-f0)*dt,E['thins']) if E['thins'] and '_smoke_' in name else 1.   # the files leave fire and smoke their full strength for a second and more; CS2's own picture doesn't
                S+=[(dict(s,blood=True,a=s['a']*left,**(dict(power=s['power']*E['fire']*heat*H,c=(s['c'][0],s['c'][1]*H**.17,s['c'][2]*H**.06)) if s['lit']<.5 else {})),cube) for s in b.shapes(E['glow'])]
        for b,(f0,_,cube) in zip(blasts,live):
            if E['bloom'] and f>=max(f0,1) and (f-f0)*dt<.8:
                scene.frame_set(f)
                S+=[(s,cube) for s in bloom(scene,b,at(f).translation.copy(),(f-f0+.5)*dt,E['bloom'])]
        if not S or f<1: continue
        z=impacts.draw(S,at(f),files,mats,dict(Q,sparks=1.,pull=not solid,solid=solid),name='Explosion')
        if z: o=bpy.data.objects.new('Explosion %d'%f,z[0]); o.location=z[1]; col.objects.link(o); impacts.plain(o); impacts.show(o,f,f); n+=1; most=max(most,len(z[0].polygons))
    scene.cycles.transparent_max_bounces=max(scene.cycles.transparent_max_bounces,Q['layers']); print('ONE explosions',len(blasts),'frames',n,'most cards',most)
