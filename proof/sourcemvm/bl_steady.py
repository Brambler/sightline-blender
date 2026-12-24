"""Gun and hands alone, every frame, small and quick. -- <out> <first> <last>"""
import bpy,sys,os,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'src/Python/blender'))
from blender_take_preview import enable_optix
from bpy_extras.object_utils import world_to_camera_view
a=sys.argv[sys.argv.index('--')+1:]; out,f0,f1=a[0],int(a[1]),int(a[2]); os.makedirs(out,exist_ok=True); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); fp=bpy.data.scenes['First-person models']
c=fp.camera; print('CAM',[(f,main.frame_set(f),fp.frame_set(f),round(c.data.shift_x,5),round(c.data.angle,5))[3:] for f in range(1,9)])
s=fp; s.render.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=4; s.cycles.use_denoising=False; s.render.resolution_percentage=50; s.render.use_persistent_data=True; s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGBA'
for f in range(f0,f1+1):
    main.frame_set(f); fp.frame_set(f); s.render.filepath=f'{out}/{f:04d}.png'; b=time.time(); bpy.ops.render.render(write_still=True,scene=s.name); print('RENDERED',f,'%.1fs'%(time.time()-b),flush=True)
