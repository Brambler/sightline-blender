import bpy,sys,os,math,bmesh,traceback,random
W=sys.argv[sys.argv.index('--')+1];sys.path.insert(0,W+'/scripts');from common import *
from math import sin,cos,pi
log=open(W+'/fold.log','w');say=lambda *a:print(*a,file=log,flush=True)
def pigment(m,h,emit=.36):
    b=princ(m);q=N(m); unlink(q,b,'Base Color','Metallic','Roughness','Normal','Emission Color','Emission Strength');b.inputs['Base Color'].default_value=rgb(h);b.inputs['Roughness'].default_value=1;b.inputs['Metallic'].default_value=0;b.inputs['Specular IOR Level'].default_value=.03;b.inputs['Emission Color'].default_value=rgb(h);b.inputs['Emission Strength'].default_value=emit
    m.cycles.emission_sampling='NONE'
def mat(c,e=.36):
    m=newmat(c)[0];pigment(m,c,e);return m
ink='10273A'; red='E63321';gold='F9AC3C';ivory='FFF1CB';blue='16617C'; jade='55ADAA';dusk='284365'
def main():
    sc=bpy.context.scene
    for o in list(bpy.data.objects):
        if o.type=='LIGHT':o.hide_render=True
        if o.type!='MESH':continue
        nm=o.name.lower()+' '+' '.join(s.name.lower() for s in o.material_slots)
        if any(k in nm for k in ('blocker','steam_001','skybox','cloud','beech','foliage','bush','tree','branch','cedar_creek_logo','cedar_creek_sign')):o.hide_render=True
    rules=[('asphalt','628392'),('gravel',dusk),('grass',jade),('dirt',jade),('concrete_floor','EDC490'),('metal_corrugated','FFEDBC'),('nuke_silo_001',red),('nuke_silo','FFEDCA'),('metal_crate_001b',red),('metal_crate','176782'),('rollup',blue),('metal_door',red),('concrete_wall_006',gold),('concrete','F4D9A4'),('curb',ink),('railing',red),('pipe',red),('trim',ink),('roof_ac',dusk),('vent',blue),('industrial',dusk),('pole',ink),('light_fixture',gold),('fence',ink),('chainlink',ink),('window',jade),('wire',ink),('joist',red),('black_simple',ink),('sign',red),('stripe',gold)]
    for m in list(bpy.data.materials):
        if not princ(m):continue
        n=m.name.lower();color=next((c for k,c in rules if k in n),'B36447' if keep_alpha_overlay(n) else 'B6C7B5');pigment(m,color)
    for o in list(bpy.data.objects):
        if 'metal_crate_001b_0_fragment8' in o.name:
            for sl in o.material_slots:sl.link='OBJECT';sl.material=mat(blue)
    # Remove wall faces fully within mini's facade, retaining the floor (toolkit cut).
    lo=B((470,-1830,-417)); hi=B((867,-1770,-221)); mn=[min(lo[k],hi[k]) for k in range(3)];mx=[max(lo[k],hi[k]) for k in range(3)];cut=0
    for o in list(bpy.data.objects):
        if o.type!='MESH' or o.hide_render:continue
        bb=[o.matrix_world@Vector(c) for c in o.bound_box]
        if any(max(p[k] for p in bb)<mn[k] or min(p[k] for p in bb)>mx[k] for k in range(3)): continue
        if o.data.users>1:o.data=o.data.copy()
        M=o.matrix_world; bm=bmesh.new();bm.from_mesh(o.data);inside=[all(mn[k]-1e-3<=(M@v.co)[k]<=mx[k]+1e-3 for k in range(3)) for v in bm.verts];kill=[f for f in bm.faces if all(inside[v.index] for v in f.verts) and not(abs((M.to_3x3()@f.normal).normalized().z)>.7 and (M@f.calc_center_median()).z<-400*S)]
        if kill: cut+=len(kill);bmesh.ops.delete(bm,geom=kill,context='FACES');bm.to_mesh(o.data)
        bm.free()
    say('cut',cut)
    black,r,g,white,sea=[mat(c) for c in (ink,red,gold,ivory,blue)];glow=mat('FF3613',1.1);glow2=mat('FFCF66',1.1)
    def cube(p,d,m):
        bpy.ops.mesh.primitive_cube_add(size=1,location=B(p));o=bpy.context.object;o.scale=(d[1]*S,d[0]*S,d[2]*S);o.data.materials.append(m);return o
    def line(points,rad,m):
        cv=bpy.data.curves.new('silk','CURVE');cv.dimensions='3D';cv.bevel_depth=rad*S;cv.bevel_resolution=1;sp=cv.splines.new('POLY');sp.points.add(len(points)-1)
        for pt,v in zip(sp.points,points):pt.co=(*B(v),1)
        o=link(bpy.data.objects.new('silk',cv));cv.materials.append(m)
    def lantern(p,s,alt=False):
        x,y,z=p; verts=[];faces=[];ids=[];n=20
        profile=[(0,0,0),(8,0,0),(8,-3,0),(11,-4,2),(14,-8,1),(15,-14,1),(15,-20,1),(14,-26,1),(11,-30,1),(8,-31,2),(8,-34,0),(0,-34,0)]
        for j,(rad,dz,mi) in enumerate(profile):
            for k in range(n):
                a=k*2*pi/n; verts.append(B((x+s*rad*cos(a),y+s*rad*sin(a),z+s*dz)))
                if j:
                    v=n*(j-1)+k;w=n*(j-1)+(k+1)%n;faces.append([v,w,w+n,v+n]);ids.append(mi if k%5 else (3 if mi==1 else mi))
        me=bpy.data.meshes.new('lantern');me.from_pydata(verts,[],faces);o=link(bpy.data.objects.new('lantern',me))
        for m in (black,glow2 if alt else glow,g,r):me.materials.append(m)
        for poly,i in zip(me.polygons,ids):poly.material_index=i
        for dz,rad in [(-9,14.4),(-17,15.2),(-25,14.4)]:line([(x+s*rad*cos(k*pi/10),y+s*rad*sin(k*pi/10),z+s*dz) for k in range(21)],.28*s,black)
        line([(x,y,z-34*s),(x,y,z-43*s)],.7*s,g);line([(x,y,z-43*s),(x+1*s,y,z-52*s)],1.65*s,r)
    for j,(x,z,sag) in enumerate([(130,-102,68),(535,-58,86),(1040,-32,72)]):
        def pos(t):return (x+100*t,-1750-1140*t,z-4*sag*t*(1-t))
        line([pos(k/64) for k in range(65)],1.1,black)
        for i in range(1,11):lantern(pos(i/11),.86+j*.16,i%3==0)
    # Temple lintel with swept layered eaves.
    for x in (484,848):
        cube((x,-1794,-317),(15,22,198),r);cube((x,-1794,-398),(21,27,36),black);cube((x,-1794,-379),(20,27,4),g)
    for dz,w,d,h,m in [(0,396,32,17,r),(11,418,39,6,g),(20,440,64,14,black),(31,408,49,9,sea),(38,382,35,6,black)]:
        cube((666,-1798,-224+dz),(w,d,h),m)
    for y in (-1830,-1822):
        for dz,rad,m in [(0,6,black),(-5,1.7,g)]:line([(666+v,y,-202+dz+32*(v/242)**6) for v in range(-242,243,4)],rad,m)
    for x in (496,830):lantern((x,-1824,-224),1.65)
    # Flying folded birds. Every facet has a coloured reverse fold.
    paper=[mat(h,.63) for h in ('FFF7D8','DA9A4D','FFCC70','E83D23','951D26','F36533','194865','07213C','428B98')];rand=random.Random(77)
    def mesh(name,verts,tris,mi):
        me=bpy.data.meshes.new(name);me.from_pydata([B(v) for v in verts],[],[t[:-1] for t in tris]);o=link(bpy.data.objects.new(name,me))
        for m in paper:me.materials.append(m)
        for poly,t in zip(me.polygons,tris):poly.material_index=t[-1]+mi
        return o
    def crane(i,goal,delay,size,style,speed):
        mi=style*3;body=mesh('fold',[(0,0,.19),(.29,0,0),(-.28,0,0),(0,.12,.035),(0,-.12,.035),(0,0,-.14),(.5,0,.55),(.51,.03,.45),(.67,0,.39),(-.74,0,.4),(-.27,0,-.05)],[(0,1,3,0),(0,3,2,2),(0,2,4,0),(0,4,1,2),(3,1,5,1),(2,3,5,2),(4,2,5,1),(1,4,5,2),(3,6,1,0),(4,6,1,2),(1,6,7,1),(6,7,8,0),(3,2,9,2),(4,2,9,0),(9,2,10,1)],mi)
        wings=[]
        for sign in (-1,1):
            w=mesh('pleat',[(.21,0,.03),(-.21,0,.03),(-.32,sign*.88,.12),(.04,sign*.3,.12),(-.27,sign*.35,.05)],[(0,1,3,2),(0,3,2,0),(1,4,3,1),(3,4,2,2)],mi);w.parent=body;wings.append(w)
        phase=rand.random()*6.28;start=373+delay;body.rotation_mode='QUATERNION';prev=None
        for f in range(start-1,492,2):
            t=max(f-start,0)/60;u=t*speed;v=np.array(goal,dtype=float);v[2]+=28*sin(t*4+phase);p=np.array([605.,-1792.,-342.])+v*u+np.array([0,0,85*(1-math.exp(-u*5))]);body.location=B(p);body.rotation_quaternion=B(v).to_track_quat('Y','Z') @ Matrix.Rotation(pi,4,'Z').to_quaternion() @ Matrix.Rotation(.4*sin(t*5+phase),4,'Y').to_quaternion()
            if prev:body.rotation_quaternion.make_compatible(prev)
            prev=body.rotation_quaternion.copy();body.scale=[max(.00001,min(1,t*6))*size]*3
            for name in ('scale','location','rotation_quaternion'):body.keyframe_insert(name,frame=f+1)
            for sign,w in zip((-1,1),wings):w.rotation_euler.y=-sign*(.32+.76*sin(t*10+phase));w.keyframe_insert('rotation_euler',frame=f+1)
        body.scale=[.000001]*3;body.keyframe_insert('scale',frame=1)
    for i in range(33):
        # Local flight vector: approaching the lens + lateral and vertical spread
        lat=rand.choice((-1,1))*rand.uniform(105,415);up=rand.uniform(-40,255);sp=rand.uniform(.48,1.12);delay=rand.randint(0,45)
        if i<4:lat,up,sp,delay=[(-121,24,.84,6),(115,4,.79,19),(-180,55,.66,34),(108,12,.65,46)][i]
        crane(i,(-365+lat*.66,-318-lat*.75,up),delay,rand.uniform(28,60) if i>=4 else 63,[0,1,0,1,2][i%5],sp)
    crane(33,(-421,-245,-46),17,66,0,.90)
    crane(34,(-325,-362,-65),49,59,1,.86)
    crane(35,(-340,-277,-29),56,78,0,.91)
    sc.world=bpy.data.worlds.new('paper');sc.world.color=(.035,.04,.05)
    l=bpy.data.lights.new('woodcut','SUN');l.energy=3.65;l.angle=.015;o=link(bpy.data.objects.new('woodcut',l));o.rotation_mode='QUATERNION';o.rotation_quaternion=B((.42,.55,-.72)).normalized().to_track_quat('-Z','Y')
    l=bpy.data.lights.new('gate','AREA');l.energy=545;l.size=4;l.color=(1,.65,.3);o=link(bpy.data.objects.new('gate',l));o.location=B((670,-1660,-250))
    bpy.ops.wm.save_as_mainfile(filepath=W+'/fold.blend');say('saved')
try:main()
except BaseException:say(traceback.format_exc())
log.close()
