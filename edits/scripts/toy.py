"""blender base.blend --python toy.py -- W : the toy-brick look, with the mini garage's front built from real bricks that burst when the shot lands. Saves toy.blend."""
import sys,os; W=sys.argv[sys.argv.index('--')+1]; sys.path.insert(0,W+'/scripts')
from common import *; import random,traceback,bmesh
log=open(W+'/toy.log','w')
def say(*a): print(*a,file=log,flush=True)
K=373; HOLE=(605.,-1786.,-347.)
def main():
    sc=bpy.context.scene; sc.camera.data.clip_end=1.2e6*S; n={}
    for o in bpy.data.objects:
        if o.type!='MESH': continue
        ms=' '.join(m.name.lower() for m in o.data.materials if m)
        if any(k in o.name.lower() or k in ms for k in('blocker','steam_001','sky','cloud','beech','branch','tree','foliage','bush')): o.hide_render=True
    U=.0254*16   # one stud = 16 units, about 0.41 m
    def plastic(bs,rough=.22): 
        bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=0; bs.inputs['Coat Weight'].default_value=.35; bs.inputs['Coat Roughness'].default_value=.08
    def studs(q,P,A,u):
        c=[q.math('SUBTRACT',q.math('FRACT',q.math('DIVIDE',P[k],u)),.5) for k in(0,1)]; r=q.math('SQRT',q.math('ADD',q.math('MULTIPLY',c[0],c[0]),q.math('MULTIPLY',c[1],c[1]))); up=q.math('GREATER_THAN',A[2],.7); 
        c2=[q.math('ADD',c[k],(-.10,.08)[k]) for k in(0,1)]; r2=q.math('SQRT',q.math('ADD',q.math('MULTIPLY',c2[0],c2[0]),q.math('MULTIPLY',c2[1],c2[1]))); studs.shade=q.math('MULTIPLY',q.math('MULTIPLY',q.math('SUBTRACT',1.,q.ramp(r2,.30,.36)),q.ramp(r,.30,.325)),up); return q.math('MULTIPLY',q.math('SUBTRACT',1.,q.ramp(r,.285,.325)),up),r,up
    def bricks(q,bs,cols,u=U,h=None,vary=.16,L=4,mixp=0.):
        """brick courses on the walls (running bond), studs on anything facing up"""
        h=h or u*.6*2; p,P,A=q.geo(); row=q.math('FLOOR',q.math('DIVIDE',P[2],h)); odd=q.math('MULTIPLY',q.math('FLOORED_MODULO',row,2.),u*L/2)
        ax=q.math('ADD',q.math('MULTIPLY',P[0],q.math('LESS_THAN',A[0],.6)),q.math('MULTIPLY',P[1],q.math('GREATER_THAN',A[0],.6))); sx=q.math('ADD',ax,odd); bl=q.math('FLOOR',q.math('DIVIDE',sx,u*L))
        dz=q.math('MULTIPLY',q.math('PINGPONG',q.math('DIVIDE',P[2],h),.5),h); dx=q.math('MULTIPLY',q.math('PINGPONG',q.math('DIVIDE',sx,u*L),.5),u*L); st,r,up=studs(q,P,A,u); wall=q.math('SUBTRACT',1.,up); d=q.math('MINIMUM',dz,dx); seam=q.math('MAXIMUM',q.ramp(d,.006,.022),up)
        w=q.white(row,bl,q.math('FLOOR',q.math('MULTIPLY',A[0],1.9))); col=rgb(cols[0])
        if len(cols)>1:
            cr=q.add('ShaderNodeValToRGB'); cr.color_ramp.interpolation='CONSTANT'; E=cr.color_ramp.elements; E[0].color=rgb(cols[0]); E[1].position=1-mixp; E[1].color=rgb(cols[1])
            for i,c in enumerate(cols[2:]): x=E.new(1-mixp+mixp*(i+1)/(len(cols)-1)); x.color=rgb(c)
            q.l.new(q.white(bl,row,3.),cr.inputs[0]); col=cr.outputs[0]
        col=q.scale(col,q.math('MULTIPLY',q.math('ADD',1-vary*.6,q.math('MULTIPLY',w,vary)),q.math('ADD',.42,q.math('MULTIPLY',seam,.58))))
        ringd=q.math('MULTIPLY',q.math('MULTIPLY',q.ramp(r,.30,.33),q.math('SUBTRACT',1.,q.ramp(r,.33,.40))),up); col=q.scale(col,q.math('SUBTRACT',1.,q.math('MULTIPLY',ringd,.25))); col=q.scale(col,q.math('SUBTRACT',q.math('ADD',1.,q.math('MULTIPLY',st,.16)),q.math('MULTIPLY',studs.shade,.5)))
        for i in('Base Color','Roughness','Metallic','Normal'): unlink(q,bs,i)
        q.l.new(col,bs.inputs['Base Color']); plastic(bs); q.l.new(q.bump(q.math('ADD',seam,q.math('MULTIPLY',st,1.6)),.05,None,.7),bs.inputs['Normal'])
    def plain(q,bs,c,rough=.22):
        for i in('Base Color','Roughness','Metallic','Normal','Emission Color'): unlink(q,bs,i)
        bs.inputs['Base Color'].default_value=rgb(c); plastic(bs,rough)
    RULE=[('hr_asphalt','ground'),('gravel','green'),('grass','green'),('dirt','green'),('concrete_floor','tan'),('concrete_polished','tan'),('hr_metal_corrugated','house'),('nuke_silo_001','dome'),('nuke_silo','tank'),('metal_crate_002','blue'),('metal_crate_001b','red'),('metal_crate','blue'),('rollup','door'),('metal_door','grey'),('hr_concrete_wall_006','inner'),('hr_concrete','mini'),('concrete','mini'),('curb','yellow'),('railing','p_red'),('pipe','p_green'),('trim','p_white'),('roof_ac','p_orange'),('vent','p_orange'),('industrial','p_white'),('pole','p_white'),('light_fixture','p_white'),('fence_wire','p_white'),('chainlink','p_white'),('window','p_sky'),('wire','p_dark'),('joist','p_red'),('black_simple','p_dark')]
    for m in list(bpy.data.materials):
        bs=princ(m)
        if not bs: continue
        nm=m.name.lower(); q=N(m)
        if keep_alpha_overlay(nm): unlink(q,bs,'Base Color','Metallic','Normal'); bs.inputs['Base Color'].default_value=rgb('FFD21F' if 'logo' not in nm else 'E3000B'); plastic(bs); continue
        r=next((r[1] for r in RULE if r[0] in nm),'mini'); n[r]=n.get(r,0)+1
        if r=='ground': bricks(q,bs,['8C949C'],vary=.05)
        elif r=='green': bricks(q,bs,['3FA34D'],vary=.05)
        elif r=='tan': bricks(q,bs,['E8D3A2'],vary=.05)
        elif r=='house': bricks(q,bs,['F4F4F0','DDE6EE','FFD21F'],mixp=.16)
        elif r=='tank': bricks(q,bs,['EDEFF2','C9D6E2'],mixp=.3,L=6)
        elif r=='dome': bricks(q,bs,['FFD21F','FFB400'],mixp=.3)
        elif r=='blue': bricks(q,bs,['0A6BD1','2C8BF0'],mixp=.3)
        elif r=='red': bricks(q,bs,['D8121C','F0323A'],mixp=.3)
        elif r=='yellow': bricks(q,bs,['FFD21F'],vary=.06)
        elif r=='door': plain(q,bs,'3FB6E8')
        elif r=='grey': plain(q,bs,'9AA3AD')
        elif r=='inner': bricks(q,bs,['FFE9B8','FFDDA0'],mixp=.3)
        elif r=='mini': bricks(q,bs,['F58A1F','FF9F38'],mixp=.35)
        else: plain(q,bs,{'p_red':'D8121C','p_green':'2FA84F','p_white':'F4F4F0','p_orange':'F58A1F','p_sky':'5FC4F2','p_dark':'2B2F36'}[r])
    say(n)
    near=next((o for o in bpy.data.objects if 'metal_crate_001b_0_fragment8' in o.name),None)
    if near:
        m=bpy.data.materials.new('green bin'); m.use_nodes=True; bricks(N(m),princ(m),['1E9E4A','34B85F'],mixp=.3)
        for s_ in near.material_slots: s_.link='OBJECT'; s_.material=m
    # ---- cut mini's front wall out of the map
    lo=B((470,-1830,-417)); hi=B((867,-1770,-221)); mn=[min(lo[k],hi[k]) for k in range(3)]; mx=[max(lo[k],hi[k]) for k in range(3)]; cut=0
    for o in list(bpy.data.objects):
        if o.type!='MESH' or o.hide_render: continue
        bb=[o.matrix_world@Vector(c) for c in o.bound_box]
        if any(max(p[k] for p in bb)<mn[k] or min(p[k] for p in bb)>mx[k] for k in range(3)): continue
        if o.data.users>1: o.data=o.data.copy()
        M=o.matrix_world; bm=bmesh.new(); bm.from_mesh(o.data); inside=[all(mn[k]-1e-3<=(M@v.co)[k]<=mx[k]+1e-3 for k in range(3)) for v in bm.verts]; kill=[f for f in bm.faces if all(inside[v.index] for v in f.verts) and not (abs((M.to_3x3()@f.normal).normalized().z)>.7 and (M@f.calc_center_median()).z<-400*S)]
        if kill: cut+=len(kill); bmesh.ops.delete(bm,geom=kill,context='FACES'); bm.to_mesh(o.data)
        bm.free()
    say('faces cut',cut)
    # ---- the new front: real bricks in running bond
    def brickmesh(nx,ny,name,h=9.6,u=8.):
        bm=bmesh.new(); g=.12; ret=bmesh.ops.create_cube(bm,size=1.)
        for v in bm.verts: v.co=Vector((v.co.x*(nx*u-g),v.co.y*(ny*u-g),v.co.z*(h-g)))
        bmesh.ops.bevel(bm,geom=list(bm.edges),offset=.35,segments=1,affect='EDGES')
        for i in range(nx):
            for j in range(ny): r=bmesh.ops.create_cone(bm,cap_ends=True,segments=14,radius1=u*.3,radius2=u*.29,depth=1.7); bmesh.ops.translate(bm,verts=r['verts'],vec=((i-nx/2+.5)*u,(j-ny/2+.5)*u,h/2+.75))
        for v in bm.verts: v.co=Vector((v.co.y,-v.co.x,v.co.z))*S
        me=bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); return me
    PC={}
    def pmat(c):
        if c not in PC: m,q,b=newmat('brick '+c); b.inputs['Base Color'].default_value=rgb(c); plastic(b); PC[c]=m
        return PC[c]
    ME={k:brickmesh(k,2,f'brick{k}x2') for k in(1,2,4)}; random.seed(11); X0,X1,Z0,H=484.,864.,-408.,9.6; R=[]
    rows=int(round((-222-Z0)/H))
    for r in range(rows):
        z=Z0+H*(r+.5); x=X0-(16 if r%2 else 0)
        while x<X1-.1:
            a=max(x,X0); b=min(x+32,X1); L=b-a; x+=32
            k=4 if L>=31 else 2 if L>=15 else 1
            if L<7: continue
            cx=(a+b)/2; door=576<=cx<=768 and z<-290; frame=(560<=cx<576 or 768<cx<=784) and z<-280 or (560<=cx<=784 and -290<=z<-272)
            c=random.choice(['3FB6E8','5CC6F2','2FA3D6']) if door else 'F4F4F0' if frame else random.choice(['F58A1F','F58A1F','FF9F38','FFB400'])
            o=bpy.data.objects.new('mini brick',ME[k]); link(o); o.location=B((cx,-1784,z)); m=pmat(c)
            if not o.material_slots: 
                for me in ME.values():
                    if not me.materials: me.materials.append(m)
            o.material_slots[0].link='OBJECT'; o.material_slots[0].material=m; R.append((o,cx,z,k))
    say('bricks',len(R))
    # loose small pieces packed inside the wall, so the burst is full of bits
    for i in range(150):
        cx=random.uniform(520,850) if i%3==0 else random.gauss(640,70); cx=min(max(cx,496),852); z=random.uniform(-400,-240); o=bpy.data.objects.new('bit',ME[1]); link(o); o.scale=(random.choice([.55,.7,.9]),)*3; o.location=B((cx,-1765+random.uniform(-6,6),z)); o.rotation_euler=[random.uniform(0,6) for _ in range(3)]; o.material_slots[0].link='OBJECT'; o.material_slots[0].material=pmat(random.choice(['D8121C','FFD21F','1E9E4A','0A6BD1','F4F4F0','F58A1F'])); o.hide_render=True; o.keyframe_insert('hide_render',frame=1); o.hide_render=False; o.keyframe_insert('hide_render',frame=K+1); R.append((o,cx,z,0))
    # ---- physics: held until the shock reaches each brick, then thrown and left to Bullet
    sc.frame_set(1); bpy.ops.rigidbody.world_add(); rw=sc.rigidbody_world; rw.substeps_per_frame=12; rw.solver_iterations=20; rw.time_scale=1.; rw.point_cache.frame_start=K-6; rw.point_cache.frame_end=500; sc.use_gravity=True; sc.gravity=(0,0,-13.5)
    col=bpy.data.collections.new('rb'); rw.collection=col
    def solid(a,b):
        bpy.ops.mesh.primitive_cube_add(size=1); o=bpy.context.object; p,q=B(a),B(b); o.location=(p+q)/2; o.scale=[abs(q[k]-p[k]) for k in range(3)]; o.hide_render=True; col.objects.link(o); o.rigid_body.type='PASSIVE'; o.rigid_body.collision_shape='BOX'; o.rigid_body.friction=.7; o.rigid_body.restitution=.25; o.rigid_body.collision_collections=[True]*20; return o
    solid((-900,-2600,-440),(1600,-1888,-416)); solid((470,-1888,-440),(870,-1500,-408)); solid((440,-1792,-416),(483,-1500,-200)); solid((865,-1792,-416),(900,-1500,-200)); solid((470,-1560,-416),(870,-1530,-200)); solid((470,-1776,-226),(870,-1530,-200)); solid((171,-1925,-416),(480,-1800,-200)).location.z-=90
    # an unseen ridge along the line of sight to the player behind the door: rubble slides off it instead of hiding them
    me=bpy.data.meshes.new('ridge'); a_,b_=np.array([772.,-1684.]),np.array([520.,-1900.]); t_=(b_-a_)/np.linalg.norm(b_-a_); n_=np.array([-t_[1],t_[0]]); vs=[B((*(p+n_*s_*w_),z_)) for p,w_ in((a_,58),(b_,40)) for s_,z_ in((-1,-416),(1,-416),(0,-318))]; me.from_pydata(vs,[],[(0,1,2),(3,5,4),(0,3,4,1),(1,4,5,2),(2,5,3,0)]); ridge=bpy.data.objects.new('ridge',me); link(ridge); ridge.hide_render=True; col.objects.link(ridge); ridge.rigid_body.type='PASSIVE'; ridge.rigid_body.collision_shape='CONVEX_HULL'; ridge.rigid_body.friction=0.; ridge.rigid_body.collision_collections=[True]*20
    V=[]; iris=0
    for o,cx,z,k in R:
        col.objects.link(o); rb=o.rigid_body; rb.type='ACTIVE'; rb.collision_shape='BOX' if k else 'CONVEX_HULL'; rb.mass={4:4.,2:2.,1:1.,0:.4}[k]; rb.friction=.55; rb.restitution=.35; rb.linear_damping=.03; rb.angular_damping=.08; rb.use_margin=True; rb.collision_margin=.001; rb.use_deactivation=False
        dx,dz=cx-HOLE[0]-30,z-HOLE[2]; d=math.hypot(dx,dz); f0=K+1+int(d/70); e=math.exp(-d/170)
        out=-(120+880*e*random.uniform(.55,1.15)) if random.random()<.8 or k==0 else 200*e; vx=dx*(1.4+2.8*e)+random.uniform(-60,60); vz=dz*(.8+2.0*e)+random.uniform(20,190)*(.35+e); w=[random.uniform(-1,1)*(3+15*e) for _ in range(3)]
        vx*=.5; vz*=.6; out*=.42
        if cx<555: vx=-random.uniform(60,260); out=-random.uniform(10,120)
        if 555<=cx<=715 or k==0:   # the way to the player behind the door opens like an iris: sideways and up, not at the camera
            ax,az=cx-635,z+392; m=math.hypot(ax,az)+1e-3; iris+=1; rb.collision_collections=[i==1+iris%19 for i in range(20)]; sp=random.uniform(620,980)*(1. if k else .8); vx=sp*ax/m+random.uniform(-60,60); vz=sp*max(az/m,.12)*.8+random.uniform(40,140); out=-random.uniform(30,190)
            if abs(ax)<30 and az<60: vx=math.copysign(random.uniform(620,900),ax)
        v=B((vx,out,vz)); p=o.location.copy(); r0=Vector(o.rotation_euler); rb.kinematic=True; rb.keyframe_insert('kinematic',frame=1); o.keyframe_insert('location',frame=f0-1); o.keyframe_insert('rotation_euler',frame=f0-1); 
        for g_ in(1,2,3): o.location=p+v/60*g_; o.rotation_euler=r0+Vector(w)/60*g_; o.keyframe_insert('location',frame=f0-1+g_); o.keyframe_insert('rotation_euler',frame=f0-1+g_)
        rb.kinematic=True; rb.keyframe_insert('kinematic',frame=f0+1); rb.kinematic=False; rb.keyframe_insert('kinematic',frame=f0+2); V.append(f0)
        for la in o.animation_data.action.layers:
            for st in la.strips:
                for cb in st.channelbags:
                    for fc in cb.fcurves:
                        for kp in fc.keyframe_points: kp.interpolation='CONSTANT' if 'kinematic' in fc.data_path or 'hide' in fc.data_path else 'LINEAR'
    say('released over frames',min(V)-1,max(V)-1); poses=[]
    for f in range(K-6,501):
        sc.frame_set(f); dg=bpy.context.evaluated_depsgraph_get(); poses.append([o.evaluated_get(dg).matrix_world.copy() for o,*_ in R])
    bpy.ops.rigidbody.world_remove()
    np.savez(W+'/poses.npz',P=np.array([[np.array(m) for m in p] for p in poses],'f4'),k=np.array([r[3] for r in R]),s=np.array([tuple(r[0].scale) for r in R]))
    for i,(o,cx,z,k) in enumerate(R):
        hide=k==0; o.animation_data_clear(); o.rotation_mode='QUATERNION'; s_=o.scale.copy(); prev=None
        if hide: o.hide_render=True; o.keyframe_insert('hide_render',frame=1); o.hide_render=False; o.keyframe_insert('hide_render',frame=K+1)
        for j,P in enumerate(poses):
            l,q,_=P[i].decompose()
            if prev and prev.dot(q)<0: q.negate()
            prev=q; o.location=l; o.rotation_quaternion=q; o.keyframe_insert('location',frame=K-6+j); o.keyframe_insert('rotation_quaternion',frame=K-6+j)
        o.scale=s_
    a=np.array([[tuple(P[i].translation) for i in range(len(R))] for P in poses]); say('moved (m) by last frame: median %.2f max %.2f'%(np.median(np.linalg.norm(a[-1]-a[0],axis=1)),np.linalg.norm(a[-1]-a[0],axis=1).max()),'before release',np.abs(a[5]-a[0]).max())
    # ---- light: a sunny afternoon, plus a lamp in the garage
    w=bpy.data.worlds.new('sky'); sc.world=w; w.use_nodes=True; q=N(w); bg=next(x for x in q.n if x.type=='BACKGROUND'); tc=q.add('ShaderNodeTexCoord'); x=q.add('ShaderNodeSeparateXYZ'); q.l.new(tc.outputs['Generated'],x.inputs[0]); q.l.new(q.mix(q.ramp(x.outputs[2],-.05,.6),rgb('E6F6FF'),rgb('58B4F5')),bg.inputs[0]); bg.inputs[1].default_value=.85
    l=bpy.data.lights.new('sun','SUN'); l.energy=3.6; l.angle=.012; l.color=(1,.95,.85); o=link(bpy.data.objects.new('sun',l)); o.rotation_mode='QUATERNION'; o.rotation_quaternion=B((.42,.55,-.62)).normalized().to_track_quat('-Z','Y')
    l=bpy.data.lights.new('garage','AREA'); l.energy=260; l.size=3.5; l.color=(1,.93,.8); o=link(bpy.data.objects.new('garage',l)); o.location=B((670,-1660,-250))
    l=bpy.data.lights.new('bang','POINT'); l.color=(1,.8,.5); l.shadow_soft_size=.2; o=link(bpy.data.objects.new('bang',l)); o.location=B((605,-1815,-345))
    for f,e in((1,0),(K,0),(K+1,1500),(K+5,500),(K+12,0)): l.energy=e; l.keyframe_insert('energy',frame=f)
    # toy clouds
    m,q,b=newmat('cloud'); b.inputs['Base Color'].default_value=(.9,.9,.9,1); plastic(b,.4); b.inputs['Emission Color'].default_value=(1,1,1,1); b.inputs['Emission Strength'].default_value=.18; random.seed(5)
    for az,el,ds,sz in((-30,24,9000,900),(-14,19,12000,1100),(4,27,9500,800),(20,20,12000,1200),(33,29,9000,800),(47,21,12000,1200),(62,27,10000,900),(80,20,12000,1100),(-48,28,9000,900)):
        a,e=math.radians(az),math.radians(el); c=[-100+ds*math.cos(e)*math.cos(a),-2000+ds*math.cos(e)*math.sin(a),-352+ds*math.sin(e)]
        for i in range(9):
            t=(i-4)/4; r=sz*(.42-.24*abs(t))*random.uniform(.85,1.15); bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=r*S); o=bpy.context.object; bpy.ops.object.shade_smooth(); o.data.materials.append(m); o.location=B((c[0]-math.sin(a)*t*sz,c[1]+math.cos(a)*t*sz,c[2]+random.uniform(0,.12)*sz)); o.scale=(1,1,.8); o.visible_shadow=False
    cast_players(W); bpy.ops.wm.save_as_mainfile(filepath=W+'/toy.blend'); say('saved')
try: main()
except BaseException: say(traceback.format_exc())
log.close()
