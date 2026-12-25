"""A grenade's blast from CS2's own particle files: fireball, smoke, embers, streaks and bits."""
import bpy,math,random
import impacts,fx_sim as F
from fire import cooling
U=.0254
SKIP=('decal','distort','_light','flash_ana','rope','sparktrails','smoketrails','debris.')
def thin(age,when):
    """How much of a blast's smoke is left after `age` seconds."""
    a,b=when; return min(max((b-age)/(b-a),0),1)**1.4
def hot(age,much):
    """How many times brighter the fire is right after the bang: white-hot, orange after .2 s, the files' own from .4 s. The hotter, the yellower."""
    return 1+much*math.exp(-age/.09)
def light_up(scene,col,b,watts,color,last,dt):
    """The bang lights the room for a moment, 15 units above it as in the file's own light."""
    if b['frame']+last/dt<1: return
    L=bpy.data.lights.new('Explosion light','POINT'); L.color=color; L.shadow_soft_size=.35; o=bpy.data.objects.new(L.name,L); o.location=impacts.Vector(b['at'])+impacts.Vector((0,0,15*U)); col.objects.link(o); o.visible_camera=False
    n=math.ceil(last/dt); K=[(b['frame']-1,0.)]+[(b['frame']+i,watts*max(1-i/n,0)**1.5) for i in range(n+1)]
    for f,e in K: L.energy=e; L.keyframe_insert('energy',frame=f); o.hide_render=e<=0; o.keyframe_insert('hide_render',frame=f)
def add(scene,blasts,files,Q,E,light=None,slow=1.):
    """blasts: [{frame, at (metres)}]. E: settings explosion."""
    at=impacts.camera_path(scene); R=random.Random(E['seed']); dt=1/scene.render.fps/slow; N=scene.frame_end; col=bpy.data.collections.new('Explosions'); (scene.collection.children.get('Effects') or scene.collection).children.link(col); mats={}; n=most=0
    names=[f for f in files.tree('particles/explosions_fx/explosion_hegrenade.vpcf') if not any(k in f for k in SKIP)]; steps=max(1,math.ceil(dt*240)); live=[]
    for b in blasts: live.append((b['frame'],[F.Burst(files.read(f),[x/U for x in b['at']],[0,0,1],[0,0,1],R,{0:((1,0,0),(0,1,0),(0,0,1))},True) for f in names],[tuple(c) for c in light(impacts.Vector(b['at'])+impacts.Vector((0,0,.5)))] if light else [(.35,)*3]*6))
    solid=impacts.Solid(scene,[b['at'] for b in blasts],E['reach']) if E['soft'] and blasts else None
    if solid: solid.GRID=8; solid.WIDEN=.5   # both as in CS2's shader for cards that don't blend their pictures
    for _,B,_ in live:
        for b in B: b.wisps=True
    for b in blasts if E['light'] else []: light_up(scene,col,b,E['light'],E['light_color'],E['light_seconds'],dt)
    for f in range(min((x[0] for x in live),default=N+1),N+1):
        S=[]
        for f0,B,cube in live:
            if f<f0 or f>f0+E['seconds']/dt: continue
            for b,name in zip(B,names):
                for _ in range(steps): b.step(dt*(.5 if f==f0 else 1)/steps)
                heat=cooling((f-f0)*dt,dict(cools=E['cools'],gone=[1e6,2e6]))[0] if E['cools'] and '_smoke_' in name else 1.; H=hot((f-f0)*dt,E['hot']) if '_smoke_' in name else 1.; left=thin((f-f0)*dt,E['thins']) if E['thins'] and '_smoke_' in name else 1.   # the files leave fire and smoke their full strength for a second and more; CS2's own picture doesn't
                S+=[(dict(s,blood=True,a=s['a']*left,**(dict(power=s['power']*E['fire']*heat*H,c=(s['c'][0],s['c'][1]*H**.17,s['c'][2]*H**.06)) if s['lit']<.5 else {})),cube) for s in b.shapes(E['glow'])]
        if not S or f<1: continue
        z=impacts.draw(S,at(f),files,mats,dict(Q,sparks=1.,pull=not solid,solid=solid),name='Explosion')
        if z: o=bpy.data.objects.new('Explosion %d'%f,z[0]); o.location=z[1]; col.objects.link(o); impacts.plain(o); impacts.show(o,f,f); n+=1; most=max(most,len(z[0].polygons))
    scene.cycles.transparent_max_bounces=max(scene.cycles.transparent_max_bounces,Q['layers']); print('ONE explosions',len(blasts),'frames',n,'most cards',most)
