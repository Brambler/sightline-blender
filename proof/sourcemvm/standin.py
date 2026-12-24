"""A plain ground, sun and sky in place of the map, for quick low-memory tests. -- <muzzle json> <out.blend>"""
import bpy,sys,json,os
from mathutils import Vector
sys.path.insert(0,os.path.join(os.environ['SOURCEMVM'],'src/Python/blender')); from blender_take import source_position
a=sys.argv[sys.argv.index('--')+1:]; m=next(x for x in json.load(open(a[0]))['muzzle'] if x); p=source_position(m[:3]); bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene
me=bpy.data.meshes.new('ground'); n=20; L=200; me.from_pydata([(p.x-L+2*L*i/n,p.y-L+2*L*j/n,p.z-60*.0254) for j in range(n+1) for i in range(n+1)],[],[(j*(n+1)+i,j*(n+1)+i+1,(j+1)*(n+1)+i+1,(j+1)*(n+1)+i) for j in range(n) for i in range(n)]); g=bpy.data.objects.new('ground',me); s.collection.objects.link(g)
mt=bpy.data.materials.new('ground'); mt.use_nodes=True; b=next(x for x in mt.node_tree.nodes if x.bl_idname=='ShaderNodeBsdfPrincipled'); b.inputs['Base Color'].default_value=(.16,.16,.17,1); b.inputs['Roughness'].default_value=.9; me.materials.append(mt)
ld=bpy.data.lights.new('sun','SUN'); ld.energy=4; ld.angle=.01; o=bpy.data.objects.new('sun',ld); o.rotation_euler=(.7,.2,.6); s.collection.objects.link(o); w=bpy.data.worlds.new('sky'); s.world=w; w.use_nodes=True; k=next(x for x in w.node_tree.nodes if x.bl_idname=='ShaderNodeBackground'); k.inputs[0].default_value=(.35,.55,.9,1); k.inputs[1].default_value=.8
bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('STANDIN saved')
