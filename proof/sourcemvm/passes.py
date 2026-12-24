"""One frame of a finished scene split into its kinds of light, before the tone curve. <out folder> <frames>. On the processor, about 5 GB for Nuke. OFF, NODIFF, SHINE, TEX, SPP, PERCENT: see below."""
import bpy,sys,os,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
out,frames=sys.argv[sys.argv.index('--')+1:][:2]; s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); r=s.render; c=s.cycles
c.device='CPU'; r.use_border=False; r.resolution_percentage=int(os.environ.get('PERCENT') or 25); r.use_simplify=True; print('PASS texture limit was',c.texture_limit_render); c.texture_limit_render=os.environ.get('TEX') or 'OFF'; c.samples=int(os.environ.get('SPP') or 32); c.use_denoising=False; r.use_persistent_data=False
L=[l for l in s.view_layers if l.use]; print('PASS layers',[l.name for l in L],'bounces',c.max_bounces,c.diffuse_bounces,c.glossy_bounces,'clamp',c.sample_clamp_direct,c.sample_clamp_indirect,'fast gi',c.use_fast_gi,'exposure',s.view_settings.exposure,c.film_exposure)
for o in bpy.data.objects:
    if o.type=='VOLUME': o.hide_render=True
from mathutils import Vector
import re
off=os.environ.get('OFF',''); cam=s.camera.matrix_world.translation; tot={}
s.frame_set(int(frames.split(',')[0])); cam=s.camera.matrix_world.translation.copy()
for o in s.objects:
    if o.type!='LIGHT': continue
    k=(o.data.type,re.sub(r'[\d.]+$','',o.name)[:40],tuple(c.name for c in o.users_collection)[:2],o.visible_diffuse,o.visible_glossy,o.visible_camera,o.hide_render,round(o.data.diffuse_factor,2),bool(o.light_linking.receiver_collection)); t=tot.setdefault(k,[0,0.,1e9]); t[0]+=1; t[1]+=o.data.energy; t[2]=min(t[2],(o.matrix_world.translation-cam).length)
    if o.data.type in off.split(',') : o.hide_render=True
for k,t in sorted(tot.items(),key=str): print('PASS lamps',t[0],'power %.3g'%t[1],'nearest %.1f m'%t[2],k)
print('PASS world',[(n.bl_idname[14:],n.label) for n in s.world.node_tree.nodes])
if 'WORLD' in off: s.world=None
if os.environ.get('SHINE'):   # let the sun shine on baked surfaces too, glints only
    for o in s.objects:
        if o.type=='LIGHT' and o.data.type=='SUN' and o.data.energy>1: o.light_linking.receiver_collection=None; o.visible_diffuse=False
if os.environ.get('NODIFF'):
    for o in s.objects:
        if o.type in('MESH','CURVE'): o.visible_diffuse=False
for l in L:
    for k in('use_pass_emit','use_pass_environment','use_pass_diffuse_direct','use_pass_diffuse_indirect','use_pass_diffuse_color','use_pass_glossy_direct','use_pass_glossy_indirect','use_pass_glossy_color','use_pass_transmission_direct','use_pass_transmission_indirect','use_pass_ambient_occlusion','use_pass_normal','use_pass_position'): setattr(l,k,True)
r.use_compositing=False; r.use_sequencer=False; i=r.image_settings
if hasattr(i,'media_type'): i.media_type='MULTI_LAYER_IMAGE'
i.file_format='OPEN_EXR_MULTILAYER'; i.color_depth='16'
for f in map(int,frames.split(',')): t=time.time(); s.frame_set(f); r.filepath=f'{out}/{f:04d}.exr'; bpy.ops.render.render(write_still=True,scene=s.name); print('PASS RENDERED',f,'%.1fs'%(time.time()-t),flush=True)
g=bpy.data.node_groups
for G in g:
    if 'baked' in G.name.lower() or 'irradiance' in G.name.lower() or 'CS2 post' in G.name or 'probe' in G.name.lower(): print('PASS group',G.name,G.users,[(n.label or n.bl_idname[14:]) for n in G.nodes][:30])
