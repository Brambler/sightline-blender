"""In Blender, without a map: a tinted darkening overlay lets twice its tint through, and a constant metal is metal."""
import bpy,sys,os,json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,os.path.join(os.environ['SOURCEMVM'],'src/Python/blender'))
import map_fixes; from blender_take_overlays import restore_overlay_blending
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene
def mat(name,vmat,tint):
    m=bpy.data.materials.new(name); m.use_nodes=True; m['vmat']=vmat; t=m.node_tree; p=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED'); i=bpy.data.images.new(name,4,4,alpha=True); i.pixels=[1.]*64; x=t.nodes.new('ShaderNodeTexImage'); x.image=i; x.label='BASE COLOR'; c=t.nodes.new('ShaderNodeMix'); c.data_type='RGBA'; c.blend_type='MULTIPLY'; c.label='Color Factor'; next(k for k in c.inputs if k.name=='Factor' and k.type=='VALUE').default_value=1
    A,B=(next(k for k in c.inputs if k.type=='RGBA' and k.name==n) for n in 'AB'); t.links.new(x.outputs[0],A); B.default_value=(*tint,1); t.links.new(next(o for o in c.outputs if o.type=='RGBA'),p.inputs['Base Color']); t.links.new(x.outputs[1],p.inputs['Alpha']); return m,p
a,_=mat('arrow',dict(ShaderName='csgo_static_overlay.vfx',IntParams=dict(F_BLEND_MODE=3),FloatParams={},VectorParams={},TextureParams={}),(.18355,)*3)
b,pb=mat('roof',dict(ShaderName='csgo_complex.vfx',IntParams={},FloatParams=dict(g_flMetalness=1.),VectorParams={},TextureParams={}),(1,1,1)); w,pw=mat('water',dict(ShaderName='csgo_water_fancy.vfx',IntParams={},FloatParams=dict(g_flMetalness=1.),VectorParams={},TextureParams={}),(1,1,1))
assert restore_overlay_blending([a])==1
def through():
    bpy.ops.mesh.primitive_plane_add(size=4); o=bpy.context.object; o.data.materials.append(a); W=bpy.data.worlds.new('w'); W.use_nodes=True; W.node_tree.nodes['Background'].inputs[0].default_value=(1,1,1,1); s.world=W; c=bpy.data.objects.new('c',bpy.data.cameras.new('c')); s.collection.objects.link(c); c.location=(0,0,2); s.camera=c; s.render.engine='CYCLES'; s.cycles.device='CPU'; s.cycles.samples=4; s.render.resolution_x=s.render.resolution_y=16; s.view_settings.view_transform='Raw'; f=os.path.join(bpy.app.tempdir,'o.exr'); s.render.image_settings.file_format='OPEN_EXR'; s.render.filepath=f; bpy.ops.render.render(write_still=True); i=bpy.data.images.load(f); v=i.pixels[(8*16+8)*4]; bpy.data.images.remove(i); bpy.data.objects.remove(o); bpy.data.objects.remove(c); return v
u=through(); assert map_fixes.overlay_tint()==['arrow']; v=through(); print('OVERLAY before %.3f after %.3f'%(u,v)); assert abs(u-.93)<.02 and abs(v-.367)<.005,(u,v); assert map_fixes.overlay_tint()==[]
assert map_fixes.metal()==['roof'] and pb.inputs['Metallic'].default_value==1 and pw.inputs['Metallic'].default_value==0; print('OVERLAY all passed')
