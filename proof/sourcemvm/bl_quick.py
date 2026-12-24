"""Gun layer only, any take, quick. -- <out> <samples> <percent> <first> <last> [step=n] [custom=name]"""
import bpy,sys,os
h=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[h,os.path.join(os.environ.get('SOURCEMVM',h),'src/Python/blender')]
from blender_take_preview import enable_optix
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; n,pc,f0,f1=map(int,a[1:5]); step=next((int(x[5:]) for x in a if x.startswith('step=')),1); os.makedirs(out,exist_ok=True); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); s=bpy.data.scenes['First-person models']; print('INFO',main.frame_end,[o.name for o in s.objects if o.type=='MESH'],round(s.camera.data.angle,5),s.camera.data.shift_x)
r=s.render; r.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=n; s.cycles.use_denoising=True; s.cycles.denoiser='OPTIX'; r.resolution_percentage=pc; r.use_persistent_data=True; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGBA'
for f in range(f0,min(f1,main.frame_end)+1,step): main.frame_set(f); s.frame_set(f); r.filepath=f'{out}/{f:04d}.png'; bpy.ops.render.render(write_still=True,scene=s.name)
print('INFO done')
