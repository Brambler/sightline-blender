"""no_tint, self_lit and the lamps' hidden backs on made-up parts, no map needed. blender --background --factory-startup --python map_fixes_test.py"""
import bpy,sys,os
A=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'addon'); sys.path[:0]=[os.path.join(A,'worker'),os.path.join(A,'pov'),os.path.join(A,'sourcemvm','Python','blender')]
import map_fixes,lamp_shine
def group(name,rgb):
    g=bpy.data.node_groups.new(name,'ShaderNodeTree'); g.interface.new_socket('Irradiance',in_out='OUTPUT',socket_type='NodeSocketColor'); c=g.nodes.new('ShaderNodeRGB'); c.outputs[0].default_value=(*rgb,1); o=g.nodes.new('NodeGroupOutput'); g.links.new(c.outputs[0],o.inputs[0]); return g
def part(name,ints,glow=False,tint=None,probe=False,wall=False,at=0.):
    m=bpy.data.materials.new(name); m.use_nodes=True; m['vmat']={'ShaderName':'csgo_complex.vfx','IntParams':ints}; t=m.node_tree; p=next(n for n in t.nodes if n.bl_idname=='ShaderNodeBsdfPrincipled'); p.inputs['Base Color'].default_value=(0,0,0,1); p.inputs['Specular IOR Level'].default_value=0
    if tint: x=t.nodes.new('ShaderNodeMix'); x.data_type='RGBA'; x.blend_type='MULTIPLY'; x.label='Color Factor'; next(i for i in x.inputs if i.type=='RGBA' and i.name=='B').default_value=(*tint,1)
    if glow: c=t.nodes.new('ShaderNodeRGB'); c.outputs[0].default_value=(0,0,.5,1); t.links.new(c.outputs[0],p.inputs['Emission Color']); p.inputs['Emission Strength'].default_value=.5
    bpy.ops.mesh.primitive_plane_add(size=1,location=(at,0,0)); o=bpy.context.object; o.data.materials.append(m)
    if probe: o['source_probe_px']=(1.,1.,1.)
    if wall: o.data.attributes.new('source_lightmapped_face','FLOAT','FACE')
    return m
S=bpy.context.scene; [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; group('Source probe irradiance',(.25,0,0)); group('Source baked irradiance',(0,.25,0))
b=lambda m:tuple(round(x,2) for x in next(i for n in m.node_tree.nodes if n.label=='Color Factor' for i in n.inputs if i.type=='RGBA' and i.name=='B').default_value[:3])
foot,post=part('foot',{'F_NOTINT':1},tint=(.8,.4,.1),at=9),part('post',{},tint=(.8,.4,.1),at=11); assert map_fixes.no_tint()==['foot'] and b(foot)==(1,1,1) and b(post)==(.8,.4,.1)
lamp,window,dull=part('lamp',{},glow=True,probe=True,at=-1.5),part('window',{},glow=True,wall=True,at=0),part('dull',{},probe=True,at=1.5)
assert sorted(map_fixes.self_lit())==['lamp','window'],'self_lit'; assert map_fixes.self_lit()==[],'twice'
r=S.render; r.engine='CYCLES'; S.cycles.samples=1; S.cycles.device='CPU'; S.cycles.use_denoising=False; r.resolution_x,r.resolution_y=40,10; S.world=bpy.data.worlds.new('w'); S.world.use_nodes=True; S.world.node_tree.nodes['Background'].inputs[1].default_value=0; S.view_settings.view_transform='Raw'; r.image_settings.file_format='OPEN_EXR'
cd=bpy.data.cameras.new('c'); cd.type='ORTHO'; cd.ortho_scale=4; c=bpy.data.objects.new('c',cd); c.location=(0,0,5); S.collection.objects.link(c); S.camera=c
def look(): r.filepath=os.path.join(bpy.app.tempdir,'t.exr'); bpy.ops.render.render(write_still=True); i=bpy.data.images.load(r.filepath); p=list(i.pixels); bpy.data.images.remove(i); return [[round(v,2) for v in p[(5*40+x)*4:(5*40+x)*4+3]] for x in(5,20)]
got=look(); assert got==[[.25,0,.25],[0,.25,.25]],got   # its own glow, half strength, plus the light of its place
V='====0====\nclassname light_rect\ndirectlight 1\nbakespeculartocubemaps 1\nsize_params [ 40.0, 40.0, 0.15 ]\norigin [ 0.0, 0.0, 40.0 ]\nangles [ 90.0, 0.0, 0.0 ]\nbrightness 0\ncolormode 0\ncolor [ 255, 255, 255 ]\n'
from blender_take import source_position; from blender_take_stationary import basis,temperature_srgb
assert lamp_shine.add(S,V,source_position,basis,temperature_srgb)[0]==1; x=next(o for o in bpy.data.objects if o.name.startswith('Lamp shine')); x.visible_camera=True
far=look()[1]; c.location.z=1.5; above=look()[1]; c.location.z=.5; c.data.clip_start=.01; c.rotation_euler=(3.14159265,0,0); below=look()[1]; assert above==[0,.25,.25] and min(below)>1 and min(far)>1,(above,below,far)   # from close above it isn't there; from below and from far above it glows
print('map_fixes: all passed')
