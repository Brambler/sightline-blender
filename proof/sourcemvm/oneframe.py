"""Draws frames of a finished, saved scene and nothing else, as another computer would. <out folder> <frame,frame,...>"""
import bpy,sys,os,time
sys.path.insert(0,os.path.join(os.environ['SOURCEMVM'],'src/Python/blender'))
from blender_take_preview import enable_optix
out,frames=sys.argv[sys.argv.index('--')+1:][:2]; enable_optix(); s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); r=s.render; r.use_border=False; r.resolution_percentage=int(os.environ.get('PERCENT') or r.resolution_percentage); s.cycles.texture_limit_render=os.environ.get('TEX') or s.cycles.texture_limit_render
if os.environ.get('SAVEAS'): bpy.context.preferences.filepaths.save_version=0; bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(bpy.data.filepath),os.environ['SAVEAS']),copy=True,compress=True,relative_remap=False); print('INFO saved lighter copy',os.environ['SAVEAS'],'textures at most',s.cycles.texture_limit_render)
print('INFO scene',r.resolution_x,r.resolution_y,r.resolution_percentage,'samples',s.cycles.samples,'format',r.image_settings.file_format,'frames',s.frame_start,s.frame_end,'compositor',bool(getattr(s,'compositing_node_group',None) or getattr(s,'node_tree',None)))
print('INFO outside files',len([1 for i in bpy.data.images if i.source in('FILE','SEQUENCE') and not i.packed_file and i.users]),'volumes',len(bpy.data.volumes),'libraries',len(bpy.data.libraries))
for f in map(int,frames.split(',')): t=time.time(); s.frame_set(f); r.filepath=f'{out}/{f:04d}.png'; bpy.ops.render.render(write_still=True,scene=s.name); print('INFO RENDERED',f,'%.1fs'%(time.time()-t),flush=True)
