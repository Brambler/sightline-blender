"""blender candy.blend --python shot.py -- W outdir frames samples [skip-existing]: render the restyled frames as 8-bit PNG."""
import bpy,sys,os,time
W,out,fr,sm=sys.argv[-4:]; log=open(f'{W}/{out}.log','a'); sc=bpy.context.scene; os.makedirs(f'{W}/{out}',exist_ok=True)
def say(*a): print(*a,file=log,flush=True)
try:
    p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='OPTIX'; p.get_devices()
    for d in p.devices: d.use=d.type=='OPTIX'
    sc.render.engine='CYCLES'; c=sc.cycles; c.device='GPU'; c.samples=int(sm); c.use_denoising=True; c.denoiser='OPTIX'; c.max_bounces=4; c.diffuse_bounces=2; c.glossy_bounces=2; c.transparent_max_bounces=16; c.use_animated_seed=False; c.sample_clamp_indirect=4
    sc.render.use_persistent_data=True; im=sc.render.image_settings; im.file_format='PNG'; im.color_mode='RGB'; im.color_depth='8'; im.compression=30
    F=[int(x) for x in fr.split(',')] if ',' in fr or '-' not in fr else list(range(int(fr.split('-')[0]),int(fr.split('-')[1])+1))
    for f in F:
        q=f'{W}/{out}/{f:05d}.png'
        if os.path.exists(q) and '-' in fr: continue
        t=time.time(); sc.frame_set(f+1); sc.render.filepath=q; bpy.ops.render.render(write_still=True); say(f,round(time.time()-t,1))
except BaseException:
    import traceback; say(traceback.format_exc())
log.close()
