"""A fence's shadow must be a mesh, not a card. blender --background --factory-startup --python sun_shadows_test.py  (about 5 s, on the processor)"""
import bpy,os,sys,tempfile,numpy as np
sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'addon','pov')); import sun_shadows as S
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene; s.render.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=16; s.cycles.use_denoising=False; s.view_settings.view_transform='Raw'
im=bpy.data.images.new('mesh',64,64,alpha=True); a=np.zeros((64,64,4),'f'); a[:,:32,3]=1; im.pixels[:]=a.ravel(); im.pack()   # left half wire, right half hole
def quad(n,x,z,w):
    m=bpy.data.meshes.new(n); m.from_pydata([(x-w,-w,z),(x+w,-w,z),(x+w,w,z),(x-w,w,z)],[],[(0,1,2,3)]); m.uv_layers.new(name='UVMap').data.foreach_set('uv',[0,0,1,0,1,1,0,1]); o=bpy.data.objects.new(n,m); s.collection.objects.link(o); return o
def cut(name):
    m=bpy.data.materials.new(name); m.use_nodes=True; t=m.node_tree; b=next(n for n in t.nodes if n.bl_idname=='ShaderNodeBsdfPrincipled'); x=t.nodes.new('ShaderNodeTexImage'); x.image=im; t.links.new(x.outputs['Alpha'],b.inputs['Alpha']); return m
fence,leaf,crate=quad('fence',-2,1,.8),quad('leaf',0,1,.8),quad('crate',2,1,.8); fence.data.materials.append(cut('metal_chainlink_01')); leaf.data.materials.append(cut('tree_leaf')); crate.data.materials.append(bpy.data.materials.new('crate'))
pole,cable=quad('pole',-1.35,2,.1),quad('cable',.4,2,.1)   # behind a hole of the fence; behind the leaves, where the ray stops
[o.data.materials.append(crate.data.materials[0]) for o in(pole,cable)]; O=[fence,leaf,crate,pole,cable]; [setattr(o,'visible_camera',False) for o in O]
ground=quad('ground',0,0,3.2); m=bpy.data.materials.new('ground'); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); N=t.nodes.new; L=t.links.new
one=N('ShaderNodeValue'); one.outputs[0].default_value=1; d=N('ShaderNodeVectorMath'); d.operation='SCALE'; d.label=S.LABEL; d.inputs[0].default_value=(1,1,1); L(one.outputs[0],d.inputs['Scale']); e=N('ShaderNodeEmission'); L(d.outputs[0],e.inputs[0]); L(e.outputs[0],N('ShaderNodeOutputMaterial').inputs[0]); ground.data.materials.append(m)
done,left,P=S.mark(O,['chainlink']); assert len(P)==1,(done,left,P); assert S.wire(t,(0,0,1),50,.01,P)
c=bpy.data.objects.new('c',bpy.data.cameras.new('c')); c.data.type='ORTHO'; c.data.ortho_scale=6; c.location=(0,0,5); s.collection.objects.link(c); s.camera=c; r=s.render; r.resolution_x,r.resolution_y=240,80; r.image_settings.file_format='PNG'; f=os.path.join(tempfile.mkdtemp(),'t.png'); r.filepath=f; bpy.ops.render.render(write_still=True)
i=bpy.data.images.load(f); i.colorspace_settings.name='Non-Color'; q=np.array(i.pixels[:]).reshape(80,240,4)[40,:,0]; at=lambda x:float(q[int((x+3)*40)]); got={k:round(at(x),2) for k,x in dict(wire=-2.4,hole=-1.8,pole=-1.35,between=-1,leaf=-.4,cable=.4,crate=2).items()}; os.remove(f)
assert got==dict(wire=0,hole=1,pole=0,between=1,leaf=1,cable=1,crate=0),got
print('sun_shadows: all passed',got)
