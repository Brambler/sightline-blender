"""blender proof.blend --python candy.py -- W : restyle the map (materials, sky, props), save candy.blend."""
import bpy,sys,math,time,random,numpy as np,json
from mathutils import Vector,Matrix
W=sys.argv[-1]; log=open(W+'/candy.log','w'); t0=time.time()
def say(*a): print(round(time.time()-t0,1),*a,file=log,flush=True)
def rgb(h): 
    c=[int(h[i:i+2],16)/255 for i in(0,2,4)]; return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c)+(1,)
S=.0254; B=lambda p:Vector((p[1],-p[0],p[2]))*S
def main():
    sc=bpy.context.scene; sc.camera=bpy.data.objects['POV']
    for o in [o for o in bpy.data.objects if 'blocker' in o.name]: say('hidden',o.name); o.hide_render=True
    zr={}
    for o in bpy.data.objects:
        if o.type=='MESH':
            b=[(o.matrix_world@Vector(c)) for c in o.bound_box]; z=max(p.z for p in b); o['ztop']=next((h for k,h in(('nuke_silo_001b',33.2),('nuke_silo_001',19.1)) if any(m and m.name==k for m in o.data.materials)),z); c=sum(b,Vector())/8
            for m in o.data.materials: zr.setdefault(m.name,[]).append((round(z,2),round(min(p.z for p in b),2),tuple(round(x,1) for x in c),o.name))
    for k in('metal_crate_001b','nuke_silo_001','nuke_silo_001b','nuke_silo_002','hr_metal_corrugated_001'): say(k,sorted(zr.get(k,[]),reverse=True)[:7])
    class N:
        def __init__(s,m): s.t=m.node_tree; s.n=s.t.nodes; s.l=s.t.links
        def add(s,ty,**kw):
            n=s.n.new(ty)
            for k,v in kw.items(): setattr(n,k,v)
            return n
        def put(s,sock,v):
            if isinstance(v,bpy.types.NodeSocket): s.l.new(v,sock)
            else: sock.default_value=v
        def math(s,op,a,b=0.,c=None,clamp=False):
            n=s.add('ShaderNodeMath',operation=op,use_clamp=clamp); s.put(n.inputs[0],a); s.put(n.inputs[1],b)
            if c is not None: s.put(n.inputs[2],c)
            return n.outputs[0]
        def mix(s,f,a,b,mode='MIX'):
            n=s.add('ShaderNodeMix',data_type='RGBA',blend_type=mode,clamp_factor=True); s.put(n.inputs[0],f); s.put(n.inputs[6],a); s.put(n.inputs[7],b); return n.outputs[2]
        def step(s,x,e,w=.01):
            n=s.add('ShaderNodeMapRange',interpolation_type='SMOOTHSTEP'); s.put(n.inputs[0],x); s.put(n.inputs[1],e if not isinstance(e,float) else e-w); 
            if isinstance(e,float): n.inputs[2].default_value=e+w
            return n.outputs[0]
        def pos(s):
            g=s.add('ShaderNodeNewGeometry'); x=s.add('ShaderNodeSeparateXYZ'); s.l.new(g.outputs['Position'],x.inputs[0]); return g.outputs['Position'],x.outputs[0],x.outputs[1],x.outputs[2]
        def noise(s,vec,scale,detail=2.):
            n=s.add('ShaderNodeTexNoise'); s.put(n.inputs['Vector'],vec); n.inputs['Scale'].default_value=scale; n.inputs['Detail'].default_value=detail; return n.outputs[0]
    mean={}
    def avg(im):
        if im.name not in mean:
            a=np.empty(im.size[0]*im.size[1]*4,'f4'); im.pixels.foreach_get(a); a=a.reshape(-1,4)[::97,:3]; mean[im.name]=float(np.median(a@[.2126,.7152,.0722])); im.buffers_free()
        return mean[im.name]
    def upstream(sock):
        if not sock.is_linked: return None
        n=sock.links[0].from_node
        if n.type=='TEX_IMAGE': return n
        for i in n.inputs:
            r=upstream(i)
            if r: return r
    def detail(q,bs):
        """texture detail as a factor about 1"""
        c=bs.inputs['Base Color']; im=upstream(c)
        if not c.is_linked or not im or not im.image: return None,None
        src=c.links[0].from_socket; bw=q.add('ShaderNodeRGBToBW'); q.l.new(src,bw.inputs[0]); m=max(avg(im.image),.02)
        d=q.math('DIVIDE',bw.outputs[0],m); d=q.math('MINIMUM',q.math('MAXIMUM',d,.45),1.35); return src,d
    def sprinkles(q,vec,scale,base,dens=.35):
        v=q.add('ShaderNodeTexVoronoi',feature='F1'); q.put(v.inputs['Vector'],vec); v.inputs['Scale'].default_value=scale
        h=q.add('ShaderNodeHueSaturation'); 
        sep=q.add('ShaderNodeSeparateColor'); q.l.new(v.outputs['Color'],sep.inputs[0])
        cr=q.add('ShaderNodeValToRGB'); cr.color_ramp.interpolation='CONSTANT'; e=cr.color_ramp.elements
        cols=['FF4F8B','FFD23F','3EC5F1','7BE07B','FFFFFF','A66BFF']; e[0].color=rgb(cols[0]); e[1].position=1/6; e[1].color=rgb(cols[1])
        for i in range(2,6): x=e.new(i/6); x.color=rgb(cols[i])
        q.l.new(sep.outputs[0],cr.inputs[0]); mask=q.math('MULTIPLY',q.math('LESS_THAN',v.outputs['Distance'],.24),q.math('LESS_THAN',sep.outputs[1],dens)); q.n.remove(h)
        return q.mix(mask,base,cr.outputs[0]),mask
    def drip(q,ztop,depth,amp,freq):
        p,x,y,z=q.pos(); cx=q.add('ShaderNodeCombineXYZ'); q.put(cx.inputs[0],x); q.put(cx.inputs[1],y); n=q.noise(cx.outputs[0],freq,0.)
        at_=q.add('ShaderNodeAttribute',attribute_type='OBJECT',attribute_name='ztop'); e=q.math('SUBTRACT',q.math('SUBTRACT',at_.outputs['Fac'],depth),q.math('MULTIPLY',q.math('SUBTRACT',n,.35),amp)); n2=q.add('ShaderNodeMapRange',interpolation_type='SMOOTHSTEP'); q.put(n2.inputs[0],q.math('SUBTRACT',z,e)); n2.inputs[1].default_value=0; n2.inputs[2].default_value=.03; return n2.outputs[0]
    RULE=[('metal_crate_001','crate'),('metal_crate','tint','FF9CC8'),('hr_asphalt','ground'),('hr_metal_corrugated','wall'),('nuke_silo','dome'),('curbs','cane'),('railing','cane'),('metal_pipe','cane'),('rollup','tint','8FE3D0'),('concrete_wall','tint','CDB4F6'),('concrete','tint','FFE3A8'),('door','tint','7FD6F2'),('trim','tint','FFFFFF'),('roof_ac','tint','FFC1DD'),('ventilation','tint','FFD98A'),('chainlink','tint','FFFFFF'),('wires','tint','FF86B9'),('web_joist','tint','C2A5F5'),('gravel','tint','A9EBC0'),('grass','tint','A9EBC0'),('recycle','tint','8FE3D0')]
    n=0
    for m in list(bpy.data.materials):
        if not m.use_nodes or not m.node_tree: continue
        bs=next((x for x in m.node_tree.nodes if x.type=='BSDF_PRINCIPLED'),None)
        if not bs: continue
        nm=m.name.lower(); r=next((r for r in RULE if r[0] in nm),None)
        if any(k in nm for k in('overlay','decal','sign','logo','text','marking','window','glass','steam','noparking','stripe','tape')): r=None
        if not r: continue
        q=N(m); src,d=detail(q,bs)
        if d is None: d=1.
        kind=r[1]; col=None; rough=.45
        if kind=='tint': col=rgb(r[2])
        if kind=='crate':
            p,x,y,z=q.pos(); s=q.math('FRACT',q.math('MULTIPLY',q.math('ADD',q.math('ADD',x,y),z),.9)); k=q.step(q.math('PINGPONG',s,.5),.25,.012)
            col=q.mix(k,rgb('FF5FA2'),rgb('FFB3D4')); rough=.25
        if kind=='ground':
            p,x,y,z=q.pos(); w=1.6; a=[q.math('FLOOR',q.math('DIVIDE',c,w)) for c in(x,y)]; k=q.math('FLOORED_MODULO',q.math('ADD',a[0],a[1]),2.)
            col=q.mix(k,rgb('8DE8CB'),rgb('FFF3D6')); g=[q.math('PINGPONG',q.math('DIVIDE',c,w),.5) for c in(x,y)]; e=q.step(q.math('MINIMUM',g[0],g[1]),.012,.004); col=q.mix(e,rgb('FFFFFF'),col); col,_=sprinkles(q,p,5.,col,.10); rough=.35
        if kind=='wall':
            sp=q.add('ShaderNodeSeparateColor'); q.l.new(src,sp.inputs[0]); blue=q.math('MULTIPLY',q.math('SUBTRACT',q.math('DIVIDE',sp.outputs[2],q.math('MAXIMUM',sp.outputs[0],.02)),1.35),1.6,clamp=True)
            col=q.mix(blue,rgb('E3CCFF'),rgb('FF7DB6'))
        if kind=='dome':
            p,x,y,z=q.pos(); col,_=sprinkles(q,p,1.1,rgb('FF8CC6'),.55); rough=.2
        if kind=='cane':
            p,x,y,z=q.pos(); s=q.math('FRACT',q.math('MULTIPLY',q.math('ADD',q.math('ADD',x,y),z),1.6)); col=q.mix(q.step(q.math('PINGPONG',s,.5),.25,.02),rgb('FF3D6E'),rgb('FFFFFF')); rough=.2
        if not isinstance(col,bpy.types.NodeSocket): v=q.add('ShaderNodeRGB'); v.outputs[0].default_value=col; col=v.outputs[0]
        d=q.math('POWER',d,.6) if not isinstance(d,float) else d
        vm=q.add('ShaderNodeVectorMath',operation='SCALE'); q.l.new(col,vm.inputs[0]); q.put(vm.inputs['Scale'],d); col=vm.outputs[0]
        ice=None
        if kind=='crate': ice=drip(q,0,.22,.75,1.7)
        if kind=='dome': ice=drip(q,0,3.2,7.,.35)
        if ice is not None:
            col=q.mix(ice,col,rgb('FFF8EE')); bp=q.add('ShaderNodeBump'); bp.inputs['Distance'].default_value=.06; q.put(bp.inputs['Height'],ice)
            if bs.inputs['Normal'].is_linked: q.l.new(bs.inputs['Normal'].links[0].from_socket,bp.inputs['Normal'])
            q.l.new(bp.outputs[0],bs.inputs['Normal'])
        for s in('Base Color','Roughness','Metallic'):
            for l in list(bs.inputs[s].links): q.l.remove(l)
        q.l.new(col,bs.inputs['Base Color']); bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=0; bs.inputs['Coat Weight'].default_value=.25 if kind in('crate','dome','cane') else 0; n+=1
    say('restyled',n)
    # sky
    w=bpy.data.worlds.new('candy sky'); sc.world=w; w.use_nodes=True; q=N(w); bg=next(x for x in q.n if x.type=='BACKGROUND')
    tc=q.add('ShaderNodeTexCoord'); x=q.add('ShaderNodeSeparateXYZ'); q.l.new(tc.outputs['Generated'],x.inputs[0]); cr=q.add('ShaderNodeValToRGB'); q.l.new(x.outputs[2],cr.inputs[0]); e=cr.color_ramp.elements
    e[0].color=rgb('FFD9EC'); e[0].position=0; e[1].position=.75; e[1].color=rgb('6FB8FF'); k=e.new(.22); k.color=rgb('FFB5DC'); k=e.new(.45); k.color=rgb('B9A6FF')
    dv=q.add('ShaderNodeVectorMath',operation='DIVIDE'); cb=q.add('ShaderNodeCombineXYZ'); zz=q.math('ADD',q.math('MAXIMUM',x.outputs[2],0.),.18)
    for i in range(3): q.put(cb.inputs[i],zz)
    q.l.new(tc.outputs['Generated'],dv.inputs[0]); q.l.new(cb.outputs[0],dv.inputs[1]); c=q.noise(dv.outputs[0],1.3,7.); mr=q.add('ShaderNodeMapRange',interpolation_type='SMOOTHSTEP'); q.put(mr.inputs[0],c); mr.inputs[1].default_value=.48; mr.inputs[2].default_value=.64
    q.l.new(q.mix(q.math('MULTIPLY',mr.outputs[0],.92),cr.outputs[0],rgb('FFF6FB')),bg.inputs[0]); bg.inputs[1].default_value=.95
    l=bpy.data.lights.new('sun','SUN'); l.energy=3.4; l.angle=.009; l.color=(1,.973,.863); o=bpy.data.objects.new('sun',l); sc.collection.objects.link(o); o.rotation_mode='QUATERNION'; o.rotation_quaternion=Vector((.2192,-.4494,-.866)).to_track_quat('-Z','Y')
    # props
    def mat(name,c,rough=.25,stripe=None,scale=1.,spr=0,axis=None):
        m=bpy.data.materials.new(name); m.use_nodes=True; q=N(m); bs=next(x for x in q.n if x.type=='BSDF_PRINCIPLED'); v=rgb(c); tc=q.add('ShaderNodeTexCoord').outputs['Object']
        if stripe:
            s=q.add('ShaderNodeSeparateXYZ'); q.l.new(tc,s.inputs[0]); a=q.math('ARCTAN2',s.outputs[1],s.outputs[0]); r=q.math('SQRT',q.math('ADD',q.math('MULTIPLY',s.outputs[0],s.outputs[0]),q.math('MULTIPLY',s.outputs[1],s.outputs[1])))
            f=q.math('FRACT',q.math('ADD',q.math('DIVIDE',a,2*math.pi),q.math('MULTIPLY',r if axis=='r' else s.outputs[2],scale))); v=q.mix(q.step(q.math('PINGPONG',f,.5),.25,.01),rgb(c),rgb(stripe))
        if spr: v,_=sprinkles(q,tc,spr,v,.6)
        q.put(bs.inputs['Base Color'],v); bs.inputs['Roughness'].default_value=rough; bs.inputs['Coat Weight'].default_value=.3; return m
    def obj(m,loc,rot=(0,0,0),sc_=(1,1,1),smooth=True):
        o=bpy.context.object; o.location=loc; o.rotation_euler=rot; o.scale=sc_; o.data.materials.clear(); o.data.materials.append(m)
        if smooth: bpy.ops.object.shade_smooth()
        return o
    cams={}
    for f in (0,88,200): sc.frame_set(f+1); cams[f]=(sc.camera.matrix_world.copy(),sc.camera.data.angle)
    def at(f,px,py,dist):
        """world point seen at pixel (px,py) of 1920x1080 in frame f, dist metres away"""
        M,a=cams[f]; t=math.tan(a/2); d=(M.to_3x3()@Vector(((px/960-1)*t,(1-py/540)*t*9/16,-1))).normalized(); return M.translation+d*dist
    def ground(p): return Vector((p.x,p.y,0))
    zg=cams[88][0].translation.z-1.6
    def donut(p,R,c,yaw):
        M=Matrix.Translation(p)@Matrix.Rotation(yaw,4,'Z')@Matrix.Rotation(math.radians(72),4,'X')
        bpy.ops.mesh.primitive_torus_add(major_radius=R,minor_radius=R*.42,major_segments=96,minor_segments=40); a=obj(mat('dough','F2B56B',.6),(0,0,0)); a.matrix_world=M
        bpy.ops.mesh.primitive_torus_add(major_radius=R,minor_radius=R*.45,major_segments=128,minor_segments=48); b=obj(mat('icing '+c,c,.15,spr=7/R),(0,0,0)); me=b.data
        import bmesh; bm=bmesh.new(); bm.from_mesh(me)
        for v in list(bm.verts):
            an=math.atan2(v.co.y,v.co.x); r=math.hypot(v.co.x,v.co.y)-R
            if v.co.z<R*.06*math.sin(an*9)+R*.05*math.sin(an*5+1): bm.verts.remove(v)
        bm.to_mesh(me); bm.free(); b.matrix_world=M
    def cone(p,h,c):
        bpy.ops.mesh.primitive_cone_add(vertices=64,radius1=.02*h,radius2=.2*h,depth=.55*h); obj(mat('waffle','E8A657',.6,'C98234',.6/h*10),p+Vector((0,0,.275*h)))
        for i in range(6):
            r=h*(.21-.034*i); bpy.ops.mesh.primitive_torus_add(major_radius=r*.62,minor_radius=r*.5,major_segments=64,minor_segments=24); obj(mat('cream'+str(i),c,.3),p+Vector((0,0,h*(.58+.062*i))),(math.radians(5),0,i),(1,1,.9))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=h*.05); obj(mat('cherry','E8173F',.1),p+Vector((0,0,h*.97)))
    def lolly(p,h,a,b,yaw):
        bpy.ops.mesh.primitive_cylinder_add(radius=h*.018,depth=h); obj(mat('stick','FFFFFF'),p+Vector((0,0,h/2)))
        bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=h*.24,depth=h*.07); o=obj(mat('lolly'+a,a,.1,b,3/(h*.24),axis='r'),p+Vector((0,0,h)),(math.radians(90),0,yaw),smooth=False)
    def balloon(p,r,c):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r,segments=48,ring_count=24); obj(mat('balloon'+c,c,.08),p,sc_=(1,1,1.2)); bpy.ops.mesh.primitive_cylinder_add(radius=r*.012,depth=r*4); obj(mat('string','FFFFFF'),p-Vector((0,0,r*3.1)))
    yaw=lambda f:cams[f][0].to_euler('XYZ').z
    base=lambda f,px,d:Vector((*at(f,px,540,d).xy,zg))
    cone(base(88,1065,150),62,'FFF1F7'); cone(base(200,470,150),66,'FFD0E6'); lolly(base(88,1240,120),36,'FF4F8B','FFFFFF',yaw(88)); lolly(base(200,690,130),38,'3EC5F1','FFFFFF',yaw(200)); lolly(base(0,1150,140),60,'A66BFF','FFE27A',yaw(0))
    donut(at(88,1140,130,70),7.5,'FF6FB5',yaw(88)); donut(at(0,1560,-40,75),6.,'8A5BFF',yaw(0)+.4); donut(at(200,1130,70,85),7.,'5B3420',yaw(200)-.3)
    random.seed(4)
    for f,px,py,d in ((88,1190,300,60),(88,1010,60,80),(200,640,200,70),(200,1130,190,75),(0,1040,60,80),(0,1700,60,60),(200,1800,40,70),(88,880,330,95)): balloon(at(f,px,py,d),random.uniform(1.3,2.),random.choice(['FF4F8B','FFD23F','3EC5F1','7BE07B','A66BFF']))
    sc.view_settings.view_transform='Standard'
    bpy.ops.wm.save_as_mainfile(filepath=W+'/candy.blend'); say('saved')
CR=DOME=None
try:
    tops=lambda k:[ (o.matrix_world@Vector(c)).z for o in bpy.data.objects if o.type=='MESH' and any(m and m.name==k for m in o.data.materials) for c in o.bound_box]
    DOME=max(tops('nuke_silo_001')); CR=None; main()
except BaseException:
    import traceback; say(traceback.format_exc())
log.close()
