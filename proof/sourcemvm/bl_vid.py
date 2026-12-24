"""Render the whole take small, as numbered frames; skips the ones already there. -- <out> <samples> <percent> <step>"""
import bpy,sys,os,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'src/Python/blender'))
from blender_take_preview import enable_optix
a=sys.argv[sys.argv.index('--')+1:]; out,n,pc,step=a[0],int(a[1]),int(a[2]),int(a[3]); os.makedirs(out,exist_ok=True); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s)
for s in bpy.data.scenes:
    if s.name=='CS2 replay reference': continue
    s.render.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=n; s.cycles.use_denoising=True; s.cycles.denoiser='OPTIX'; s.cycles.denoising_use_gpu=True; s.render.resolution_percentage=pc; s.render.use_persistent_data=True; s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGB'
for f in range(1,main.frame_end+1,step):
    p=f'{out}/{f:04d}.png'
    if os.path.exists(p): continue
    main.frame_set(f); main.render.filepath=p; t=time.time(); bpy.ops.render.render(write_still=True,scene=main.name); print('RENDERED',f,'%.1fs'%(time.time()-t),flush=True)
