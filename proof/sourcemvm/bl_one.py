"""Finish an imported clip and render it, or save it. -- <out> <first> <last> [step=n] [shots=<file>] [settings=<file>] [save=<blend>]   Settings: settings.py"""
import bpy,sys,os,time
h=os.path.dirname(os.path.abspath(__file__)); MV=os.environ['SOURCEMVM']; sys.path[:0]=[h,os.path.join(MV,'src/Python/blender')]
from blender_take_preview import enable_optix
import recording,settings
a=sys.argv[sys.argv.index('--')+1:]; out,first,last=a[0],int(a[1]),int(a[2]); opt=dict(x.split('=',1) for x in a[3:]); q=settings.load(opt.get('settings')); enable_optix()
LOCAL=dict(game='C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo',cache=MV+'/cache',source2viewer=os.environ['LOCALAPPDATA']+'/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe')
print('ONE built',recording.finish(q,opt.get('shots'),LOCAL)); s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); last=min(last,s.frame_end); c=s.cycles; r=s.render; r.engine='CYCLES'
c.device='GPU'; c.samples=q['render']['samples']; c.use_denoising=q['render']['denoise']; c.denoiser='OPTIX'; c.denoising_use_gpu=True; r.resolution_percentage=q['render']['percent']; r.use_persistent_data=True; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGB'
if 'save' in opt: bpy.context.window.scene=s; bpy.ops.wm.save_as_mainfile(filepath=opt['save'],copy=True,compress=True); print('ONE saved',opt['save'],flush=True)
if q['render']['textures']: r.use_simplify=True; c.texture_limit_render=str(q['render']['textures'])
if first<=last: os.makedirs(out,exist_ok=True)
for f in range(first,last+1,int(opt.get('step',1))):
    r.filepath=f'{out}/{f:04d}.png'
    if os.path.exists(r.filepath): continue
    b=time.time(); s.frame_set(f); bpy.ops.render.render(write_still=True,scene=s.name); print('RENDERED',f,'%.1fs'%(time.time()-b),flush=True)
