"""blender base.blend --python space.py -- W : the space look. Saves space.blend."""
import sys,os; W=sys.argv[sys.argv.index('--')+1]; sys.path.insert(0,W+'/scripts')
from common import *; import random,traceback
log=open(W+'/space.log','w')
def say(*a): print(*a,file=log,flush=True)
KILL=191+1
def main():
    sc=bpy.context.scene; sc.camera.data.clip_end=1.2e6*S
    HIDE=('blocker','steam_001','sky','cloud'); TREE=('beech','branch','bark','tree','foliage','grass_card','bush')
    for o in bpy.data.objects:
        if o.type!='MESH': continue
        ms=' '.join(m.name.lower() for m in o.data.materials if m)
        if any(k in o.name.lower() or k in ms for k in HIDE+TREE): o.hide_render=True; say('hidden',o.name)
    def hull(q,bs,base,seam,size,off=(0,0,0),glow=None,glowP=.0,rough=.35,metal=.6,wear=.25,lights=None):
        """spaceship plating: seams, per-panel tone, scuffs, some seams lit"""
        p,P,A=q.geo(); d=q.lines(P,A,size,off); ids=[q.math('FLOOR',q.math('DIVIDE',q.math('ADD',P[k],off[k]),size[k])) if size[k] else 0. for k in range(3)]
        w=q.white(*ids); tone=q.math('ADD',.78,q.math('MULTIPLY',w,.34)); n=q.noise(p,2.3,6.,.6); tone=q.math('MULTIPLY',tone,q.math('ADD',1-wear,q.math('MULTIPLY',n,2*wear)))
        s=q.ramp(d,.008,.022); col=q.mix(s,rgb(seam),q.scale(rgb(base),tone))
        for i in('Base Color','Roughness','Metallic'): unlink(q,bs,i)
        q.l.new(col,bs.inputs['Base Color']); q.put(bs.inputs['Roughness'],q.math('ADD',rough-.1,q.math('MULTIPLY',n,.25))); bs.inputs['Metallic'].default_value=metal
        old=bs.inputs['Normal'].links[0].from_socket if bs.inputs['Normal'].is_linked else None; q.l.new(q.bump(s,.02,old),bs.inputs['Normal'])
        if glow:
            e=q.math('MULTIPLY',q.math('SUBTRACT',1.,q.ramp(d,.012,.03)),q.math('LESS_THAN',q.white(ids[2],ids[0],ids[1]),glowP)); em=q.scale(rgb(glow),q.math('MULTIPLY',e,6.))
            if lights:   # little windows: a fine cell grid, a few cells lit
                a=[q.math('FLOOR',q.math('DIVIDE',P[k],lights[k])) for k in range(3)]; g=q.lines(P,A,lights); on=q.math('MULTIPLY',q.math('LESS_THAN',q.white(*a),lights[3]),q.ramp(g,.07,.085)); on=q.math('MULTIPLY',on,q.math('LESS_THAN',A[2],.5)); em2=q.scale(rgb(lights[4]),q.math('MULTIPLY',on,1.3)); v=q.add('ShaderNodeVectorMath',operation='ADD'); q.l.new(em,v.inputs[0]); q.l.new(em2,v.inputs[1]); em=v.outputs[0]
            unlink(q,bs,'Emission Color'); q.l.new(em,bs.inputs['Emission Color']); bs.inputs['Emission Strength'].default_value=1
    def moon(q,bs):
        """dusty regolith with small craters, and a faint landing grid"""
        p,P,A=q.geo(); n=q.noise(p,.35,8.,.62); f=q.noise(p,6.,8.,.7); h=q.math('ADD',q.math('MULTIPLY',n,.35),q.math('MULTIPLY',f,.05)); rim=None
        for sc_,r in((.42,.36),(1.1,.34),(3.1,.30)):
            v=q.add('ShaderNodeTexVoronoi',feature='F1'); q.put(v.inputs['Vector'],p); v.inputs['Scale'].default_value=sc_; d=v.outputs['Distance']
            c=q.math('SUBTRACT',q.ramp(d,r*.35,r),1.); edge=q.math('MULTIPLY',q.ramp(d,r*.7,r),q.math('SUBTRACT',1.,q.ramp(d,r,r*1.35))); h=q.math('ADD',h,q.math('MULTIPLY',q.math('ADD',c,q.math('MULTIPLY',edge,.7)),.22/sc_)); rim=edge if rim is None else q.math('MAXIMUM',rim,edge)
        col=q.mix(q.ramp(n,.3,.7),rgb('4E4F5C'),rgb('9A98A6')); col=q.mix(q.math('MULTIPLY',rim,.35),col,rgb('D6D2DC')); col=q.scale(col,q.math('ADD',.72,q.math('MULTIPLY',f,.5)))
        for i in('Base Color','Roughness','Metallic','Normal'): unlink(q,bs,i)
        q.l.new(col,bs.inputs['Base Color']); bs.inputs['Roughness'].default_value=.95; bs.inputs['Metallic'].default_value=0; q.l.new(q.bump(h,.6,None,.8),bs.inputs['Normal'])
        # scorched, glowing crater where the star lands
        g=q.add('ShaderNodeVectorMath',operation='DISTANCE'); q.l.new(p,g.inputs[0]); g.inputs[1].default_value=HIT; dd=g.outputs['Value']; k=q.add('ShaderNodeValue'); k.name=k.label='HEAT'; k.outputs[0].default_value=0
        cr=q.math('MULTIPLY',q.ramp(q.math('ABSOLUTE',q.math('SUBTRACT',f,.5)),.045,.0),q.math('SUBTRACT',1.,q.ramp(dd,1.2,6.5))); core=q.math('MULTIPLY',q.math('SUBTRACT',1.,q.ramp(dd,.2,2.6)),q.ramp(f,.35,.7)); e=q.math('MULTIPLY',q.math('ADD',q.math('MULTIPLY',cr,9.),q.math('MULTIPLY',core,14.)),k.outputs[0])
        unlink(q,bs,'Emission Color'); q.l.new(q.scale(rgb('FF7A2E'),e),bs.inputs['Emission Color']); bs.inputs['Emission Strength'].default_value=1; heats.append((k,q.t))
    heats=[]; n={}
    RULE=[('hr_asphalt','moon'),('gravel','moon'),('grass','moon'),('dirt','moon'),('concrete_floor','moon'),('hr_metal_corrugated','white'),('nuke_silo_001','gold'),('nuke_silo','tank'),('metal_crate_002','crateB'),('metal_crate_001b','crateR'),('metal_crate','crateB'),('rollup','door'),('metal_door','door'),('hr_concrete','base'),('concrete','base'),('curb','edge'),('railing','edge'),('pipe','gold'),('trim','dark'),('roof','dark'),('vent','dark'),('industrial','dark'),('ac0','dark'),('pole','dark'),('light_fixture','dark'),('wire','fencewire'),('chainlink','dark'),('window','glass')]
    for m in list(bpy.data.materials):
        bs=princ(m)
        if not bs: continue
        nm=m.name.lower(); q=N(m)
        if keep_alpha_overlay(nm):     # painted lines, logos and signs become light
            unlink(q,bs,'Base Color','Metallic'); bs.inputs['Base Color'].default_value=(.01,.01,.02,1); c='35E0FF' if 'park' in nm or 'arrow' in nm or 'tape' in nm else 'FF4FD0' if 'logo' in nm else 'FFB84D'; bs.inputs['Emission Color'].default_value=rgb(c); bs.inputs['Emission Strength'].default_value=2.2 if 'logo' not in nm else 3.; n['light']=n.get('light',0)+1; continue
        r=next((r[1] for r in RULE if r[0] in nm),'base'); n[r]=n.get(r,0)+1
        if 'chainlink_fence_wire' in nm: r='energy'
        if r=='moon': moon(q,bs)
        elif r=='white': hull(q,bs,'9AA0B4','1B2030',(2.44,2.44,1.22),glow='3FD8FF',glowP=.10,rough=.35,metal=.35,wear=.18,lights=(.9,.9,.30,.022,'FFC27A'))
        elif r=='tank': hull(q,bs,'5C6478','0B0E18',(3.2,3.2,1.6),glow='8E5BFF',glowP=.20,rough=.3,metal=.75,lights=(.8,.8,.26,.03,'9FE8FF'))
        elif r=='gold': hull(q,bs,'D9A24A','3A2408',(1.6,1.6,1.6),rough=.22,metal=1.,wear=.12)
        elif r=='crateB': hull(q,bs,'2F6FB8','061224',(1.3,1.3,.8),glow='37F0FF',glowP=.45,rough=.3,metal=.5)
        elif r=='crateR': hull(q,bs,'B5332B','200404',(1.4,1.4,1.0),glow='FFA23A',glowP=.40,rough=.32,metal=.5)
        elif r=='door': hull(q,bs,'7C86A0','0A0D18',(0,0,.30),glow='FF4FD0',glowP=.18,rough=.3,metal=.7)
        elif r=='base': hull(q,bs,'767B90','161A28',(1.8,1.8,1.8),glow='3FD8FF',glowP=.06,rough=.55,metal=.1)
        elif r=='edge': unlink(q,bs,'Base Color','Emission Color'); bs.inputs['Base Color'].default_value=rgb('10131F'); bs.inputs['Emission Color'].default_value=rgb('35E0FF'); bs.inputs['Emission Strength'].default_value=1.6
        elif r=='dark': hull(q,bs,'3A4054','080A12',(1.1,1.1,1.1),rough=.35,metal=.8)
        elif r=='energy': unlink(q,bs,'Base Color','Emission Color'); bs.inputs['Base Color'].default_value=rgb('16324A'); bs.inputs['Emission Color'].default_value=rgb('2FC4FF'); bs.inputs['Emission Strength'].default_value=.55
        elif r=='fencewire': unlink(q,bs,'Base Color'); bs.inputs['Base Color'].default_value=rgb('20263A')
        elif r=='glass': unlink(q,bs,'Base Color','Emission Color'); bs.inputs['Base Color'].default_value=rgb('0A1020'); bs.inputs['Emission Color'].default_value=rgb('FFB45E'); bs.inputs['Emission Strength'].default_value=.55
    say('materials',n)
    # one blue-white container keeps its own colour: the near one by the player (the red one is where the star lands)
    o=next((o for o in bpy.data.objects if 'metal_crate_001b_0_fragment8' in o.name),None); say('near container',o and o.name)
    if o:
        m=bpy.data.materials.new('module'); m.use_nodes=True; hull(N(m),princ(m),'AEB3C4','10141F',(1.4,1.4,1.0),glow='37F0FF',glowP=.45,rough=.3,metal=.4)
        for s_ in o.material_slots: s_.link='OBJECT'; s_.material=m
    # crater heat over time
    for k,t in heats:
        for f,v in((1,0),(KILL-1,0),(KILL+2,1.6),(KILL+40,.9),(KILL+140,.35),(500,.16)): k.outputs[0].default_value=v; k.outputs[0].keyframe_insert('default_value',frame=f)
    # sky lights the scene; the stars themselves are drawn at full sharpness when compositing
    w=bpy.data.worlds.new('space'); sc.world=w; w.use_nodes=True; q=N(w); bg=next(x for x in q.n if x.type=='BACKGROUND'); im=q.add('ShaderNodeTexEnvironment'); im.image=bpy.data.images.load(W+'/nebula.hdr'); q.l.new(im.outputs[0],bg.inputs[0]); bg.inputs[1].default_value=1.6
    def sun(e,ang,col,d,name): l=bpy.data.lights.new(name,'SUN'); l.energy=e; l.angle=ang; l.color=col; o=link(bpy.data.objects.new(name,l)); o.rotation_mode='QUATERNION'; o.rotation_quaternion=Vector(d).normalized().to_track_quat('-Z','Y'); return o
    SUN=B((.75,.62,-.52)); sun(4.0,.006,(1,.95,.88),SUN,'sun'); sun(.55,.4,(.45,.55,1),B((-.6,-.3,-.7)),'planet shine')
    # planets, lit by the same sun
    def planet(name,az,el,dist,diam,cols,bands,ring=None,atm='6FA8FF',seed=0):
        a,e=math.radians(az),math.radians(el); eye=(-240,-1990,-352); d=(math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)); c=B([eye[k]+d[k]*dist for k in range(3)]); r=dist*math.tan(math.radians(diam/2))*S
        bpy.ops.mesh.primitive_uv_sphere_add(segments=128,ring_count=64,radius=1); o=bpy.context.object; bpy.ops.object.shade_smooth(); o.name=name; o.scale=(r,)*3; o.location=c; o.rotation_euler=(.45,.25,seed)
        m,q,bs=newmat(name); o.data.materials.append(m); tc=q.add('ShaderNodeTexCoord').outputs['Object']; mp=q.add('ShaderNodeMapping'); q.l.new(tc,mp.inputs[0]); mp.inputs['Scale'].default_value=(1,1,bands); mp.inputs['Location'].default_value=(seed*3.1,0,0); nn=q.noise(mp.outputs[0],1.6,10.,.58); cr=q.add('ShaderNodeValToRGB'); q.l.new(nn,cr.inputs[0]); E=cr.color_ramp.elements; E[0].position=.32; E[0].color=rgb(cols[0]); E[1].position=.68; E[1].color=rgb(cols[-1])
        for i,h in enumerate(cols[1:-1]): x=E.new(.32+.36*(i+1)/(len(cols)-1)); x.color=rgb(h)
        q.l.new(cr.outputs[0],bs.inputs['Base Color']); bs.inputs['Roughness'].default_value=.8; lw=q.add('ShaderNodeLayerWeight'); lw.inputs[0].default_value=.35; g=q.add('ShaderNodeNewGeometry'); dp=q.add('ShaderNodeVectorMath',operation='DOT_PRODUCT'); q.l.new(g.outputs['Normal'],dp.inputs[0]); dp.inputs[1].default_value=-SUN.normalized(); lit=q.ramp(dp.outputs['Value'],-.25,.5)
        q.l.new(q.scale(rgb(atm),q.math('MULTIPLY',q.math('MULTIPLY',q.math('POWER',lw.outputs['Facing'],2.2),lit),1.5)),bs.inputs['Emission Color']); bs.inputs['Emission Strength'].default_value=1
        for x in(o,): x.visible_shadow=False; x.visible_diffuse=False
        if ring:
            bpy.ops.mesh.primitive_circle_add(vertices=256,radius=r*2.25,fill_type='NGON'); k=bpy.context.object; k.name=name+' ring'; k.location=c; k.rotation_euler=(math.radians(10),math.radians(20),0); m,q,bs=newmat('ring'); k.data.materials.append(m); tc=q.add('ShaderNodeTexCoord').outputs['Object']; ln=q.add('ShaderNodeVectorMath',operation='LENGTH'); q.l.new(tc,ln.inputs[0]); R=q.math('DIVIDE',ln.outputs['Value'],r); cv=q.add('ShaderNodeCombineXYZ'); q.l.new(R,cv.inputs[0]); nn=q.noise(cv.outputs[0],9.,6.,.7); al=q.math('MULTIPLY',q.math('MULTIPLY',q.ramp(R,1.25,1.4),q.math('SUBTRACT',1.,q.ramp(R,2.1,2.22))),q.ramp(nn,.32,.6)); q.l.new(al,bs.inputs['Alpha']); q.l.new(q.mix(nn,rgb(ring[0]),rgb(ring[1])),bs.inputs['Base Color']); q.l.new(q.scale(rgb(ring[1]),.35),bs.inputs['Emission Color']); bs.inputs['Emission Strength'].default_value=1; k.visible_shadow=False; k.visible_diffuse=False
    planet('giant',-9.5,17.5,600000,15,['7A3E8C','D77FA1','F3C9A5','A65A9E','F7E3C6'],5.,ring=('8E6FB8','F6D9C0'),atm='FF9AD8',seed=1.3)
    planet('blue',37,27,700000,9,['0B3D8C','1C6FC4','2E8F6A','E9F4FF'],1.3,atm='7FC4FF',seed=4.2)
    planet('moonlet',9,29,650000,2.6,['6B6470','A9A2AE','D8D2DA'],1.,atm='888899',seed=2.)
    # the star's own light: white-hot at impact, then embers
    def pt(name,loc,keys,col,rad):
        l=bpy.data.lights.new(name,'POINT'); l.color=col; l.shadow_soft_size=rad; o=link(bpy.data.objects.new(name,l)); o.location=loc
        for f,e in keys: l.energy=e; l.keyframe_insert('energy',frame=f)
        for la in l.animation_data.action.layers:
            for st in la.strips:
                for cb in st.channelbags:
                    for fc in cb.fcurves:
                        for kp in fc.keyframe_points: kp.interpolation='LINEAR'
        return o
    pt('impact',Vector(HIT)+Vector((0,0,2.2)),[(1,0),(KILL-1,0),(KILL,42000),(KILL+3,34000),(KILL+10,17000),(KILL+25,6500),(KILL+60,1800),(KILL+150,450),(500,200)],(1,.62,.32),.6)
    fall=json.load(open(W+'/fall.json')); o=pt('falling',Vector((0,0,0)),[(1,0),(fall[0][0]+1,0),(fall[0][0]+6,14000),(KILL-1,34000),(KILL,0)],(1,.8,.55),.5)
    for f,p in fall: o.location=B(p); o.keyframe_insert('location',frame=f+1)
    pt('doorflash',B((605,-1800,-345)),[(1,0),(373,0),(374,2600),(380,900),(392,0)],(.55,.75,1),.2)
    # moon rocks thrown up by the impact (ballistic, baked)
    random.seed(7); m,q,bs=newmat('rock'); moon(q,bs); g=386.*.55
    for i in range(90):
        r=random.choice([1.2,1.8,2.5,3.6,5.5]); bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=r*S); o=bpy.context.object; o.name=f'rock{i}'
        for v in o.data.vertices: v.co*=random.uniform(.7,1.2)
        o.data.materials.append(m); a=random.uniform(0,2*math.pi); sp=random.uniform(120,520); up=random.uniform(170,560); vx,vy,vz=sp*math.cos(a),sp*math.sin(a),up; x,y,z=HITS[0],HITS[1],HITS[2]+4; rot=Vector([random.uniform(-9,9) for _ in range(3)]); e=Vector((0,0,0)); o.hide_render=True; o.keyframe_insert('hide_render',frame=1); o.hide_render=False; o.keyframe_insert('hide_render',frame=KILL); dt=1/60
        for f in range(KILL,500):
            o.location=B((x,y,z)); o.rotation_euler=e
            if f%2==0 or f<KILL+4: o.keyframe_insert('location',frame=f); o.keyframe_insert('rotation_euler',frame=f)
            vz-=g*dt; x+=vx*dt; y+=vy*dt; z+=vz*dt; e=e+rot*dt
            if y<-2495 and vy<0: vy*=-.4
            if z<HITS[2]+r*.6:
                z=HITS[2]+r*.6; vz=-vz*.32 if abs(vz)>40 else 0; vx*=.6; vy*=.6; rot*=.5
    cast_players(W); bpy.ops.wm.save_as_mainfile(filepath=W+'/space.blend'); say('saved')
HITS=json.load(open(W+'/hit.json'))['ground']; HIT=B(HITS)
try: main()
except BaseException: say(traceback.format_exc())
log.close()
