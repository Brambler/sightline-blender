"""What surrounds the gun: a small all-round picture of the map from the gun's place, every <step> frames. -- <out dir> <step>"""
import bpy,sys,os,math,time
from mathutils import Euler
h=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[h,os.path.join(os.environ.get('SOURCEMVM',h),'src/Python/blender')]
from blender_take_preview import enable_optix
a=sys.argv[sys.argv.index('--')+1:]; out,step=a[0],int(a[1]); os.makedirs(out,exist_ok=True); enable_optix(); s=next(x for x in bpy.data.scenes if 'mvm_demo_in_tick' in x); N=s.frame_end; old=s.camera
c=bpy.data.cameras.new('around'); c.type='PANO'; (c if hasattr(c,'panorama_type') else c.cycles).panorama_type='EQUIRECTANGULAR'; c.clip_start=.01; c.clip_end=2000; o=bpy.data.objects.new('around',c); s.collection.objects.link(o); o.rotation_euler=Euler((math.pi/2,0,-math.pi/2)); r=s.render
r.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=96; s.cycles.use_denoising=False; r.resolution_x,r.resolution_y,r.resolution_percentage=64,32,100; r.film_transparent=True; r.use_compositing=False; r.use_sequencer=False; r.use_persistent_data=True; r.image_settings.file_format='OPEN_EXR'; r.image_settings.color_mode='RGBA'; r.image_settings.color_depth='32'; r.use_simplify=True; s.cycles.texture_limit_render='256'; t=time.time()
F=sorted({*range(1,N+1,step),N})
for f in F:
    s.camera=old; s.frame_set(f); m=old.matrix_world; o.location=m.translation-m.col[2].xyz*.45-m.col[1].xyz*.15; s.camera=o; r.filepath=f'{out}/{f:04d}.exr'
    if not os.path.exists(r.filepath): bpy.ops.render.render(write_still=True,scene=s.name)
print('INFO panoramas',len(F),'in %.0fs'%(time.time()-t))
if not os.path.exists(f'{out}/sky.exr'):
    e=bpy.data.scenes.new('only sky'); e.world=s.world; e.collection.objects.link(o); e.camera=o; q=e.render; q.engine='CYCLES'; e.cycles.samples=16; q.resolution_x,q.resolution_y,q.resolution_percentage=64,32,100; q.film_transparent=False; q.use_compositing=False; q.image_settings.file_format='OPEN_EXR'; q.image_settings.color_depth='32'; q.filepath=f'{out}/sky.exr'; bpy.ops.render.render(write_still=True,scene=e.name)
