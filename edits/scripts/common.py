import bpy,sys,math,json,numpy as np
from mathutils import Vector,Matrix
S=.0254; B=lambda p:Vector((p[1],-p[0],p[2]))*S   # Source units -> Blender metres
NS=bpy.types.NodeSocket
def rgb(h):
    c=[int(h[i:i+2],16)/255 for i in(0,2,4)]; return tuple(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c)+(1,)
class N:
    def __init__(s,m): s.t=m.node_tree; s.n=s.t.nodes; s.l=s.t.links
    def add(s,ty,**kw):
        n=s.n.new(ty)
        for k,v in kw.items(): setattr(n,k,v)
        return n
    def put(s,sock,v):
        if isinstance(v,NS): s.l.new(v,sock)
        else: sock.default_value=v
    def math(s,op,a,b=0.,c=None,clamp=False):
        n=s.add('ShaderNodeMath',operation=op,use_clamp=clamp); s.put(n.inputs[0],a); s.put(n.inputs[1],b)
        if c is not None: s.put(n.inputs[2],c)
        return n.outputs[0]
    def mix(s,f,a,b,mode='MIX'):
        n=s.add('ShaderNodeMix',data_type='RGBA',blend_type=mode,clamp_factor=True); s.put(n.inputs[0],f); s.put(n.inputs[6],a); s.put(n.inputs[7],b); return n.outputs[2]
    def ramp(s,x,a,b,smooth=True):
        n=s.add('ShaderNodeMapRange',interpolation_type='SMOOTHSTEP' if smooth else 'LINEAR'); s.put(n.inputs[0],x); s.put(n.inputs[1],a); s.put(n.inputs[2],b); return n.outputs[0]
    def scale(s,col,f):
        n=s.add('ShaderNodeVectorMath',operation='SCALE'); s.put(n.inputs[0],col[:3] if isinstance(col,tuple) else col); s.put(n.inputs['Scale'],f); return n.outputs[0]
    def geo(s):
        """position xyz (metres) and |normal| xyz, true (unbumped) normal"""
        g=s.add('ShaderNodeNewGeometry'); x=s.add('ShaderNodeSeparateXYZ'); s.l.new(g.outputs['Position'],x.inputs[0]); y=s.add('ShaderNodeSeparateXYZ'); s.l.new(g.outputs['True Normal'],y.inputs[0])
        return g.outputs['Position'],[x.outputs[k] for k in range(3)],[s.math('ABSOLUTE',y.outputs[k]) for k in range(3)]
    def noise(s,vec,scale,detail=2.,rough=.5):
        n=s.add('ShaderNodeTexNoise'); s.put(n.inputs['Vector'],vec); n.inputs['Scale'].default_value=scale; n.inputs['Detail'].default_value=detail; n.inputs['Roughness'].default_value=rough; return n.outputs[0]
    def white(s,*c):
        v=s.add('ShaderNodeCombineXYZ'); [s.put(v.inputs[k],x) for k,x in enumerate(c)]; n=s.add('ShaderNodeTexWhiteNoise',noise_dimensions='3D'); s.l.new(v.outputs[0],n.inputs['Vector']); return n.outputs['Value']
    def lines(s,P,A,size,off=(0,0,0)):
        """distance (m) to the nearest panel seam, ignoring seams parallel to the face"""
        d=None
        for k in range(3):
            if not size[k]: continue
            e=s.math('MULTIPLY',s.math('PINGPONG',s.math('DIVIDE',s.math('ADD',P[k],off[k]),size[k]),.5),size[k]); e=s.math('ADD',e,s.math('MULTIPLY',s.math('GREATER_THAN',A[k],.6),9.)); d=e if d is None else s.math('MINIMUM',d,e)
        return d
    def bump(s,h,dist,normal=None,strength=1.):
        b=s.add('ShaderNodeBump'); b.inputs['Distance'].default_value=dist; b.inputs['Strength'].default_value=strength; s.put(b.inputs['Height'],h)
        if normal is not None: s.l.new(normal,b.inputs['Normal'])
        return b.outputs[0]
def princ(m): return next((x for x in m.node_tree.nodes if x.type=='BSDF_PRINCIPLED'),None) if m.use_nodes and m.node_tree else None
def unlink(q,bs,*names):
    for s in names:
        for l in list(bs.inputs[s].links): q.l.remove(l)
def newmat(name):
    m=bpy.data.materials.new(name); m.use_nodes=True; return m,N(m),princ(m)
def link(o):
    bpy.context.scene.collection.objects.link(o); return o
def keep_alpha_overlay(nm): return any(k in nm for k in('overlay','decal','stripe','noparking','logo','text','arrow','sign','tape'))
def cast_players(W,visible=False,hide_pov=True):
    """Invisible-to-camera bodies that only cast shadows, at the demo's positions two ticks back (as CS2 draws them)."""
    T=json.load(open(W+'/bodies.json')); m,q,b=newmat('body')
    for p,F in T.items():
        me=bpy.data.meshes.new('body'); bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=10,radius=1); o=bpy.context.object; o.name='shadow body '+p; o.data.materials.append(m)
        o.visible_camera=False; o.visible_glossy=False; o.visible_diffuse=False; o.visible_transmission=False
        for f,(x,y,z,ph,a) in enumerate(F):
            if f%2 and f<len(F)-1: continue
            o.location=B((x,y,z+(36 if a else 8))); o.scale=(16*S,16*S,(36 if a else 8)*S) if a else (30*S,14*S,8*S); o.keyframe_insert('location',frame=f+1); o.keyframe_insert('scale',frame=f+1)
