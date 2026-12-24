"""Render frames as one animation so the scene stays loaded. -- <out> <samples> <percent> <first> <last>"""
import bpy,sys,os,time
h=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[h,os.path.join(h,'src/Python/blender')]
from blender_take_preview import enable_optix
import steady_cam
a=sys.argv[sys.argv.index('--')+1:]; out,n,pc,first,last=a[0],*map(int,a[1:6]); os.makedirs(out,exist_ok=True); steady_cam.fix(); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); last=min(last,main.frame_end)
for s in bpy.data.scenes:
    if s.name=='CS2 replay reference': continue
    s.render.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=n; s.cycles.use_denoising=True; s.cycles.denoiser='OPTIX'; s.cycles.denoising_use_gpu=True; s.render.resolution_percentage=pc; s.render.use_persistent_data=True; s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGB'
r=main.render; r.use_overwrite=False; r.use_file_extension=True; r.filepath=out+'/####.png'; main.frame_start,main.frame_end=first,last; T=[time.time()]
def done(s,*_): T.append(time.time()); print('RENDERED',s.frame_current,'%.1fs'%(T[-1]-T[-2]),flush=True)
bpy.app.handlers.render_write.append(done); bpy.ops.render.render(animation=True,scene=main.name)
