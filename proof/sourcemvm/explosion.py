"""A grenade's blast from CS2's own particle files: fireball, smoke, embers, streaks and bits."""
import bpy,math,random
import impacts,fx_sim as F
U=.0254
SKIP=('decal','distort','_light','flash_ana','rope','sparktrails','smoketrails','debris.')
def add(scene,blasts,files,Q,E,light=None,slow=1.):
    """blasts: [{frame, at (metres)}]. E: settings explosion."""
    at=impacts.camera_path(scene); cam=scene.camera; R=random.Random(E['seed']); dt=1/scene.render.fps/slow; N=scene.frame_end; col=bpy.data.collections.new('Explosions'); (scene.collection.children.get('Effects') or scene.collection).children.link(col); mats={}; n=most=0
    names=[f for f in files.tree('particles/explosions_fx/explosion_hegrenade.vpcf') if not any(k in f for k in SKIP)]; steps=max(1,math.ceil(dt*240)); live=[]
    for b in blasts: live.append((b['frame'],[F.Burst(files.read(f),[x/U for x in b['at']],[0,0,1],[0,0,1],R,{0:((1,0,0),(0,1,0),(0,0,1))},True) for f in names],[tuple(c) for c in light(impacts.Vector(b['at'])+impacts.Vector((0,0,.5)))] if light else [(.35,)*3]*6))
    for f in range(min((x[0] for x in live),default=N+1),N+1):
        S=[]
        for f0,B,cube in live:
            if f<f0 or f>f0+E['seconds']/dt: continue
            for b in B:
                for _ in range(steps): b.step(dt*(.5 if f==f0 else 1)/steps)
                S+=[(dict(s,blood=True,power=s['power']*(E['fire'] if s['lit']<.5 else 1.)),cube) for s in b.shapes(E['glow'])]
        if not S or f<1: continue
        z=impacts.draw(S,at(f),2*math.tan(cam.data.angle_x/2),files,mats,dict(Q,sparks=1.),name='Explosion')
        if z: o=bpy.data.objects.new('Explosion %d'%f,z[0]); o.location=z[1]; col.objects.link(o); impacts.plain(o); impacts.show(o,f,f); n+=1; most=max(most,len(z[0].polygons))
    scene.cycles.transparent_max_bounces=max(scene.cycles.transparent_max_bounces,Q['layers']); print('ONE explosions',len(blasts),'frames',n,'most cards',most)
