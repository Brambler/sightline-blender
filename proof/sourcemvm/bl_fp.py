"""Render frames of take.blend: gun and hands alone (alpha), then the whole picture. blender take.blend --python this -- <out> <samples> <mode fp|full> <tick...>"""
import bpy,sys,os,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'src/Python/blender'))
from blender_take_preview import enable_optix
a=sys.argv[sys.argv.index('--')+1:]; out,n,mode,ticks=a[0],int(a[1]),a[2],list(map(int,a[3:]))
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); fp=bpy.data.scenes['First-person models']; t0=main['mvm_demo_in_tick']
print('SCENES',[(s.name,len(s.objects),s.render.engine) for s in bpy.data.scenes]); enable_optix()
for s in (main,fp):
    s.render.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=n; s.cycles.use_denoising=True; s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGBA'

def all_col(c): 
    yield c
    for k in c.children: yield from all_col(k)
for c in all_col(fp.collection):
    print('COL',c.name,len(c.objects))
    if c.name.startswith('Gloves and attachments'): c.hide_render=True
s=fp if mode=='fp' else main; os.makedirs(out,exist_ok=True); T=list(map(int,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'ticks.txt')).read().split()))
for t in ticks:
    f=T.index(t)+1; main.frame_set(f); fp.frame_set(f); s.render.filepath=f'{out}/{mode}-{t}.png'; b=time.time(); bpy.ops.render.render(write_still=True,scene=s.name); print('RENDERED',mode,t,'in %.1fs'%(time.time()-b),flush=True)
