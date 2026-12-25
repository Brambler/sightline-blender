"""Weathered surfaces, a cloudy sky, a light on players and a focus puller, from the lifelike look (sightline-blender,
proof/sourcemvm). Kept in that study's own compact form so its fixes carry over; `look.py` calls it. Materials follow world position,
so nothing needs unwrapping. The pictures in addon/textures were made for it."""

import math
import re
from pathlib import Path

import bpy
from mathutils import Vector

TEXTURES = Path()    # set by folder.py


class G:
    """Small node-building helper; numbers and sockets mix freely."""
    def __init__(s,t): s.t=t
    def n(s,k,**p):
        x=s.t.nodes.new(k)
        for a,b in p.items(): setattr(x,a,b)
        return x
    def put(s,sock,v):
        if isinstance(v,bpy.types.NodeSocket): s.t.links.new(v,sock)
        elif v is not None:
            if hasattr(sock.default_value,'__len__') and not hasattr(v,'__len__'): v=(v,)*3
            sock.default_value=(*v,1) if hasattr(v,'__len__') and len(sock.default_value)==4 and len(v)==3 else v
    def m(s,op,a,b=None,c=None,clamp=False):
        x=s.n('ShaderNodeMath',operation=op,use_clamp=clamp)
        for i,v in enumerate((a,b,c)): s.put(x.inputs[i],v)
        return x.outputs[0]
    def v(s,op,a,b=None):
        x=s.n('ShaderNodeVectorMath',operation=op); s.put(x.inputs[0],a)
        if b is not None: s.put(x.inputs['Scale'] if op=='SCALE' else x.inputs[1],b)
        return x.outputs['Value'] if op in('DOT_PRODUCT','LENGTH') else x.outputs['Vector']
    def noise(s,p,scale,detail=4,rough=.55,dist=0.):
        x=s.n('ShaderNodeTexNoise'); s.put(x.inputs['Vector'],p); x.inputs['Scale'].default_value=scale; x.inputs['Detail'].default_value=detail; x.inputs['Roughness'].default_value=rough; x.inputs['Distortion'].default_value=dist; return x.outputs[0]
    def ramp(s,v,lo,hi,a=0.,b=1.):
        x=s.n('ShaderNodeMapRange',interpolation_type='SMOOTHSTEP'); s.put(x.inputs[0],v)
        for i,q in zip((1,2,3,4),(lo,hi,a,b)): s.put(x.inputs[i],q)
        return x.outputs[0]
    def mix(s,f,a,b,mode='MIX'):
        x=s.n('ShaderNodeMix',data_type='RGBA',blend_type=mode); s.put(x.inputs[0],f); s.put(x.inputs[6],a); s.put(x.inputs[7],b); return x.outputs[2]
    def fmix(s,f,a,b):
        x=s.n('ShaderNodeMix',data_type='FLOAT'); s.put(x.inputs[0],f); s.put(x.inputs[2],a); s.put(x.inputs[3],b); return x.outputs[0]
    def img(s,name,u,v,data=False,vec=None):
        x=s.n('ShaderNodeTexImage'); i=bpy.data.images.load(str(TEXTURES/(name+'.png')),check_existing=True); i.colorspace_settings.name='Non-Color' if data else 'sRGB'; x.image=i; x.interpolation='Cubic' if name.startswith('sky') else 'Linear'; s.put(x.inputs[0],vec or s.com(u,v,0.)); return x.outputs[0]
    def sep(s,v): x=s.n('ShaderNodeSeparateXYZ'); s.put(x.inputs[0],v); return x.outputs
    def com(s,a,b,c):
        x=s.n('ShaderNodeCombineXYZ'); [s.put(x.inputs[i],q) for i,q in enumerate((a,b,c))]; return x.outputs[0]


def world(main,S):
    """A cloud picture and stars over the physical sky, or over a plain one (`dome`). `picture` is a file in textures/, or None."""
    k=S['sky']; D=S['toward']; w=bpy.data.worlds.new('real sky'); w.use_nodes=True; t=w.node_tree; t.nodes.clear(); g=G(t); p=g.n('ShaderNodeTexCoord').outputs['Generated']; q=g.sep(p); phys=None; plain=k.get('dome')
    if plain is None:
        x=g.n('ShaderNodeTexSky',sky_type='MULTIPLE_SCATTERING',sun_disc=False,sun_elevation=math.asin(D.z),altitude=200.,air_density=1.,aerosol_density=k['aerosol'],ozone_density=1.); x.sun_rotation=math.atan2(D.x,D.y)   # zero is +Y, clockwise from above
        col=phys=x.outputs[0]
    else: col=g.mix(g.ramp(q[2],-.02,.5),tuple(1.6*x for x in plain),plain)   # a plain sky is a little brighter low down
    if k['picture']:   # 180 x 60 degrees of cloud, twice round, faded into the sky overhead; low sky keeps the physical glow towards the sun
        az=g.m('ARCTAN2',q[1],q[0]); u=g.m('SUBTRACT',k['warm'],g.m('DIVIDE',g.m('SUBTRACT',az,math.atan2(D.y,D.x)),math.pi)); el=g.m('ARCSINE',q[2]); v=g.m('DIVIDE',el,math.pi/3); pic=g.v('SCALE',g.img(k['picture'],u,g.m('MINIMUM',g.m('MAXIMUM',v,.004),.996)),6.2*k['gain'])
        if phys: glow=g.m('POWER',g.m('MAXIMUM',g.v('DOT_PRODUCT',p,tuple(D)),0.),7.); pic=g.v('ADD',pic,g.v('SCALE',phys,g.m('MULTIPLY',glow,.8)))
        col=g.mix(g.ramp(v,.98,.7),col,pic)
    if k.get('gap'):   # the clouds break open low over the horizon, towards the aim, with ragged edges
        flat=math.hypot(D.x,D.y); near=g.v('DOT_PRODUCT',g.v('NORMALIZE',g.com(q[0],q[1],0.)),(D.x/flat,D.y/flat,0.)); rag=g.m('SUBTRACT',g.noise(g.v('MULTIPLY',p,(1.,1.,3.5)),3.2,6,.6,.5),.5); high=g.m('ADD',q[2],g.m('MULTIPLY',rag,.34)); hole=g.m('MULTIPLY',g.m('MULTIPLY',g.ramp(high,.03,.08),g.ramp(high,.36,.2)),g.ramp(g.m('ADD',near,g.m('MULTIPLY',rag,.5)),.35,.85)); col=g.mix(hole,col,tuple(k['gap']*x for x in(1.,.93,.80)))
    if k.get('stars'):   # one star in a few cells of a 3D grid cut by the sphere of directions; no bright Milky Way
        vo=g.n('ShaderNodeTexVoronoi',feature='F1'); g.put(vo.inputs['Vector'],p); vo.inputs['Scale'].default_value=230.; c=g.sep(vo.outputs['Color']); few=g.m('POWER',g.ramp(c[0],.80,1.),5.); dot=g.ramp(vo.outputs[0],.16,.06); up=g.ramp(q[2],.02,.35); a=g.m('MULTIPLY',g.m('MULTIPLY',g.m('MULTIPLY',few,dot),up),2.2*k['stars']); col=g.v('ADD',col,g.v('SCALE',g.mix(c[1],(1.,.80,.62),(.68,.82,1.)),a)); col=g.v('ADD',col,g.v('SCALE',(.5,.6,1.),g.m('MULTIPLY',g.ramp(g.noise(p,2.2,6,.6,.8),.5,.8),.006*k['stars'])))
    lp=g.n('ShaderNodeLightPath'); b=g.n('ShaderNodeBackground'); g.put(b.inputs[0],col); shown=g.fmix(lp.outputs['Is Diffuse Ray'],1.,k['fill'])
    if k.get('seen'): shown=g.fmix(lp.outputs['Is Camera Ray'],shown,k['seen'])   # how bright it looks, apart from the light it gives
    g.put(b.inputs[1],g.m('MULTIPLY',k['strength'],shown)); o=g.n('ShaderNodeOutputWorld'); t.links.new(b.outputs[0],o.inputs[0]); main.world=w


def players(main,S):
    """A film crew's light on the actors: a share of the sun and a little from the camera. Only players receive it and only they shadow it."""
    c=main.collection.children.get('Players'); k=S['players']
    if not c: return
    only=bpy.data.collections.new('lit players'); w=main.collection.children.get('Weapons')
    for o in {*c.all_objects,*(w.all_objects if w else ())}: only.objects.link(o)
    for n,x,soft in(('players sun',k['sun'],3.),('players front',k['front'],60.)):
        if not x: continue
        l=bpy.data.lights.new(n,'SUN'); l.energy=S['sun']['strength']*x; l.angle=math.radians(soft); l.color=(1.,.88,.74); ob=bpy.data.objects.new(n,l); main.collection.objects.link(ob); ob.light_linking.receiver_collection=only; ob.light_linking.blocker_collection=only
        if n=='players front': ob.parent=main.camera; ob.rotation_euler=(-.35,0,0)   # from a little above the lens
        else: ob.rotation_euler=S['toward'].to_track_quat('Z','Y').to_euler()


def new_group(name,ins,outs):
    t=bpy.data.node_groups.new(name,'ShaderNodeTree')
    for n,k,d in ins:
        s=t.interface.new_socket(n,in_out='INPUT',socket_type='NodeSocket'+k)
        if d is not None: s.default_value=d
    for n,k in outs: t.interface.new_socket(n,in_out='OUTPUT',socket_type='NodeSocket'+k)
    g=G(t); return t,g,g.n('NodeGroupInput').outputs,g.n('NodeGroupOutput').inputs
CRN=[('Color','Color',(.5,.5,.5,1)),('Roughness','Float',.5),('Normal','Vector',None)]
def over(g,base,tex,mean,k): return g.mix(k,base,g.v('MULTIPLY',base,g.v('DIVIDE',tex,mean)))
def weather_group(S,ground,edges):
    """Everything follows world position, so it runs on across separate meshes."""
    w=S['wear']; t,g,i,o=new_group('weather'+' edges'*edges,CRN+[(n,'Float',.5) for n in('Dirt','Streaks','Micro','Rough add','Fade','Concrete','Panels','Edges')],[c[:2] for c in CRN]); geo=g.n('ShaderNodeNewGeometry'); P=geo.outputs['Position']; N=geo.outputs['True Normal']; p=g.sep(P); n=g.sep(N); wall=g.ramp(g.m('ABSOLUTE',n[2]),.85,.4)
    side=g.m('GREATER_THAN',g.m('ABSOLUTE',n[0]),g.m('ABSOLUTE',n[1])); u=g.fmix(side,p[0],p[1]); z=p[2]
    big=g.noise(P,.35,5,.6,.4); mid=g.noise(P,2.3,6,.62); fine=g.noise(P,38.,4,.6)
    v=g.m('DIVIDE',z,3.6); a=g.m('FRACT',v); wt=g.m('ABSOLUTE',g.m('MULTIPLY_ADD',a,2.,-1.)); s1=g.img('grime',g.m('DIVIDE',u,3.),v,True); s2=g.img('grime',g.m('MULTIPLY_ADD',u,.27,.37),g.m('ADD',v,.5),True); st=g.m('SUBTRACT',1.,g.sep(g.mix(wt,s1,s2))[0])   # two phases hide the picture's top edge
    dirt=g.m('MULTIPLY',g.ramp(g.m('MULTIPLY_ADD',mid,.5,g.m('MULTIPLY',big,.5)),.44,.7),i['Dirt']); streak=g.m('MULTIPLY',g.m('MULTIPLY',g.ramp(st,.03,.5),wall),g.m('MULTIPLY',i['Streaks'],g.ramp(big,.3,.6,.35,1.)))
    low=g.m('MULTIPLY',g.m('MULTIPLY',g.ramp(g.m('ADD',z,g.m('MULTIPLY',mid,-.5)),ground+.55,ground-.25),wall),.75*w['splash']); low=g.m('MULTIPLY',low,g.m('GREATER_THAN',z,ground-.6))
    hs=g.n('ShaderNodeHueSaturation'); g.put(hs.inputs['Color'],i['Color']); g.put(hs.inputs['Saturation'],g.m('SUBTRACT',1.,i['Fade'])); c=hs.outputs[0]
    ct=g.mix(wall,g.img('concrete',g.m('DIVIDE',p[0],3.),g.m('DIVIDE',p[1],3.)),g.img('concrete',g.m('DIVIDE',u,3.),g.m('DIVIDE',z,3.))); c=over(g,c,ct,(.36,.35,.32),i['Concrete'])
    wn=g.n('ShaderNodeTexWhiteNoise',noise_dimensions='1D'); g.put(wn.inputs['W'],g.m('FLOOR',g.m('DIVIDE',u,1.05))); c=g.v('SCALE',c,g.fmix(g.m('MULTIPLY',i['Panels'],wall),1.,g.m('MULTIPLY_ADD',wn.outputs[0],.13,.92)))
    c=g.mix(g.m('MULTIPLY',dirt,.4),c,(.17,.145,.115)); c=g.mix(g.m('MULTIPLY',streak,.8),c,(.10,.08,.06)); c=g.mix(low,c,(.12,.10,.08)); c=g.v('SCALE',c,g.fmix(mid,.88,1.1))
    r=g.m('ADD',i['Roughness'],i['Rough add']); r=g.m('ADD',r,g.m('MULTIPLY',g.m('SUBTRACT',g.m('MULTIPLY_ADD',fine,.4,g.m('MULTIPLY',mid,.6)),.5),.5)); r=g.fmix(g.m('MAXIMUM',g.m('MAXIMUM',dirt,streak),low),r,.85); nin=i['Normal']
    if edges:
        bv=g.n('ShaderNodeBevel',samples=4); bv.inputs['Radius'].default_value=.012; e=g.ramp(g.v('DOT_PRODUCT',bv.outputs[0],N),.985,.86); e=g.m('MULTIPLY',e,g.ramp(g.m('MULTIPLY_ADD',mid,.6,g.m('MULTIPLY',fine,.4)),.47,.58)); sc=g.sep(g.mix(wall,g.img('scratches',g.m('DIVIDE',p[0],1.6),g.m('DIVIDE',p[1],1.6),True),g.img('scratches',g.m('DIVIDE',u,1.6),g.m('DIVIDE',z,1.6),True)))[0]; bare=g.m('MULTIPLY',g.m('MAXIMUM',e,g.ramp(sc,.25,.7)),i['Edges'])
        c=g.mix(bare,c,g.mix(g.ramp(fine,.4,.6),(.16,.075,.04),(.19,.175,.16))); r=g.fmix(bare,r,.55); mx=g.n('ShaderNodeMix',data_type='VECTOR'); mx.inputs[0].default_value=.7; g.put(mx.inputs[4],nin); g.put(mx.inputs[5],bv.outputs[0]); nin=g.v('NORMALIZE',mx.outputs[1])
    g.put(o['Color'],c); g.put(o['Roughness'],g.m('MINIMUM',g.m('MAXIMUM',r,.08),1.)); b=g.n('ShaderNodeBump'); g.put(b.inputs['Strength'],i['Micro']); b.inputs['Distance'].default_value=.004; g.put(b.inputs['Height'],g.m('ADD',g.m('MULTIPLY',fine,.35),g.m('MULTIPLY',g.noise(P,6.,3,.5),2.2))); g.put(b.inputs['Normal'],nin); g.put(o['Normal'],b.outputs[0]); return t
def ground_group(S):
    t,g,i,o=new_group('ground',CRN,[c[:2] for c in CRN]); geo=g.n('ShaderNodeNewGeometry'); P=geo.outputs['Position']; N=geo.outputs['True Normal']; flat=g.ramp(g.sep(N)[2],.9,.98); p=g.sep(P); wear=S['wear']['on']; wet=S['wet']['amount']*S['wet']['on']
    PW=g.v('ADD',P,(S['wet']['seed']*7.3,S['wet']['seed']*3.1,0.)); big=g.noise(PW,.16,5,.6,.5); mid=g.noise(PW,1.1,6,.65,.2); stone=g.noise(P,55.,3,.6); vo=g.n('ShaderNodeTexVoronoi',feature='F1'); g.put(vo.inputs['Vector'],P); vo.inputs['Scale'].default_value=95.; pebble=g.ramp(vo.outputs[0],.05,.55,1.,0.)
    a1=g.img('asphalt',g.m('DIVIDE',p[0],2.9),g.m('DIVIDE',p[1],2.9)); ro=(.829,.559); a2=g.img('asphalt',g.m('MULTIPLY',g.m('ADD',g.m('MULTIPLY',p[0],ro[0]),g.m('MULTIPLY',p[1],ro[1])),.213),g.m('MULTIPLY',g.m('SUBTRACT',g.m('MULTIPLY',p[1],ro[0]),g.m('MULTIPLY',p[0],ro[1])),.213)); ph=g.mix(.5,a1,a2)
    level=g.m('ADD',g.m('MULTIPLY',big,.72),g.m('MULTIPLY',mid,.28)); w0=.66-.26*wet; damp=g.m('MULTIPLY',g.ramp(level,w0-.07,w0+.02),flat); pool=g.m('MULTIPLY',g.ramp(g.m('SUBTRACT',level,g.m('MULTIPLY',pebble,.012)),w0+.015,w0+.04),flat)
    if wet<=0: damp=pool=g.m('MULTIPLY',flat,0.)
    elif S['wet'].get('sky'): x=g.n('ShaderNodeGroup'); x.node_tree=S['wet']['sky']; damp,pool=(g.m('MULTIPLY',v,x.outputs[0]) for v in(damp,pool))   # dry under a roof
    c=i['Color']
    if wear:
        c=over(g,c,ph,(.125,.123,.12),.85); c=g.v('SCALE',c,g.fmix(mid,.68,1.22)); c=g.mix(g.ramp(big,.38,.7,0.,.35),c,(.20,.18,.155)); c=g.mix(g.m('MULTIPLY',g.ramp(pebble,.6,1.),.2),c,(.34,.33,.31)); spot=g.ramp(g.noise(P,.9,2,.4,.8),.66,.74); c=g.mix(g.m('MULTIPLY',spot,.5),c,(.025,.024,.023))
    c=g.mix(damp,c,g.v('SCALE',c,.5)); g.put(o['Color'],c); r=g.m('MULTIPLY_ADD',stone,.25,.7) if wear else i['Roughness']; r=g.fmix(damp,r,.42); r=g.fmix(pool,r,.04); g.put(o['Roughness'],r)
    b=g.n('ShaderNodeBump'); b.inputs['Distance'].default_value=.009; g.put(b.inputs['Strength'],g.fmix(damp,.95*wear,.55*wear)); g.put(b.inputs['Height'],g.m('ADD',g.m('ADD',pebble,g.m('MULTIPLY',stone,.7)),g.m('MULTIPLY',g.sep(ph)[1],4.))); g.put(b.inputs['Normal'],i['Normal']); rip=g.n('ShaderNodeBump'); rip.inputs['Strength'].default_value=.05; rip.inputs['Distance'].default_value=.004; g.put(rip.inputs['Height'],g.noise(P,9.,2,.5)); g.put(rip.inputs['Normal'],N); mixn=g.n('ShaderNodeMix',data_type='VECTOR'); g.put(mixn.inputs[0],pool); g.put(mixn.inputs[4],b.outputs[0]); g.put(mixn.inputs[5],rip.outputs[0]); g.put(o['Normal'],g.v('NORMALIZE',mixn.outputs[1])); return t
# words in the material's name -> dirt, streaks, micro bump, added roughness, colour fade, concrete picture, panel variation, bare edges
RULES=[(r'asphalt|blacktop|road|tarmac','ground'),(r'glass|water|decal|overlay|sign|logo|foliage|leaf|branch|grass|tree|bark|fence_wire|chainlink|card|smoke|blood|cloud|sky|noparking|stripe|arrow|_on_',None),
 (r'crate|container|cargo',(.5,.6,.35,.0,.04,0,0,1.)),(r'concrete|cement|plaster|brick|pebbledash',(.6,.8,.8,.1,.1,.75,0,0)),(r'corrugated',(.35,.9,.2,.05,.15,0,1.,0)),(r'metal|door|pipe|duct|hvac|rail|vent|roof|silo|dome|tower|curb|bollard',(.5,.6,.25,.05,.12,0,0,0)),(r'.',(.4,.4,.3,.05,.1,0,0,0))]
def floor_height(main):
    """Height of the ground under the camera, for splash dirt."""
    d=bpy.context.evaluated_depsgraph_get(); ok,p,*_=main.ray_cast(d,main.camera.matrix_world.translation,Vector((0,0,-1)),distance=6); return p.z if ok else main.camera.matrix_world.translation.z-1.6
def weather(main,S):
    w=S['wear']; z=floor_height(main); W=[weather_group(S,z,e) for e in(False,True)]; Gr=ground_group(S); done=[]; skip=[]; M={s.material for o in main.collection.children['Map'].all_objects if o.type=='MESH' and not o.hide_render for s in o.material_slots if s.material}
    for m in sorted(M,key=lambda m:m.name):
        rule=next(r for q,r in RULES if re.search(q,m.name.lower())); t=m.node_tree; b=[n for n in t.nodes if n.type=='BSDF_PRINCIPLED'] if t else []
        if rule is None or not b or (rule!='ground' and not w['on']): skip.append(m.name); continue
        for p in b:
            x=t.nodes.new('ShaderNodeGroup'); x.node_tree=Gr if rule=='ground' else W[rule[7]>0]
            for a in('Base Color','Roughness','Normal'):
                s=p.inputs[a]; k=a.replace('Base ','')
                if s.is_linked: t.links.new(s.links[0].from_socket,x.inputs[k])
                elif a!='Normal': x.inputs[k].default_value=s.default_value
                else: ge=t.nodes.new('ShaderNodeNewGeometry'); t.links.new(ge.outputs['Normal'],x.inputs[k])
                t.links.new(x.outputs[k],s)
            if rule!='ground':
                for k,v,q in zip(('Dirt','Streaks','Micro','Rough add','Fade','Concrete','Panels','Edges'),rule,(w['dirt'],w['streaks'],w['bump'],1,1,w['dirt'],w['panels'],w['edges'])): x.inputs[k].default_value=v*q
        done.append((m.name,'ground' if rule=='ground' else ''))
    print('INFO weathered',len(done),'ground',[a for a,b in done if b],'skipped',len(skip),'floor %.2f'%z)


def focus_curve(main):
    """What the middle of the picture looks at, eased over time like a focus puller."""
    d=bpy.context.evaluated_depsgraph_get(); n=main.frame_end; R=[]; now=main.frame_current; K=list(range(1,n+1,4))
    for f in K:
        main.frame_set(f); m=main.camera.matrix_world; d=bpy.context.evaluated_depsgraph_get(); q=[]
        for u in(-.06,0,.06):
            for v in(-.04,.0,.05):
                ok,p,*_=main.ray_cast(d,m.translation+(m.to_3x3()@Vector((u,v,-1))).normalized()*.6,(m.to_3x3()@Vector((u,v,-1))).normalized()); q.append((p-m.translation).length if ok else 200.)
        R.append(sorted(q)[len(q)//2])
    main.frame_set(now); inv=[1/max(1.,x) for x in R]; s=inv[0]; out=[]
    for x in inv: s+=(x-s)*.22; out.append(1/s)   # about 0.3 s to settle, in 1/distance as a lens moves
    return K,out
