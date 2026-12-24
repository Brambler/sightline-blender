"""blender X.blend --python render.py -- W outdir frames samples [pct]: Cycles, linear RGBA + Z per frame as zlib'd float16 (.z), Z in Source units."""
import bpy,sys,os,time,zlib,numpy as np
A=sys.argv[sys.argv.index('--')+1:]; W,out,fr,sm=A[:4]; pct=int(A[4]) if len(A)>4 else 100
os.makedirs(f'{W}/{out}',exist_ok=True); log=open(f'{W}/{out}.log','a')
def say(*a): print(*a,file=log,flush=True)
try:
    import OpenImageIO as oiio
    sc=bpy.context.scene; p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='OPTIX'; p.get_devices()
    for d in p.devices: d.use=d.type=='OPTIX'
    sc.render.engine='CYCLES'; c=sc.cycles; c.device='GPU'; c.samples=int(sm); c.use_denoising=True; c.denoiser='OPTIX'; c.max_bounces=4; c.diffuse_bounces=2; c.glossy_bounces=2; c.transmission_bounces=2; c.transparent_max_bounces=20; c.use_animated_seed=False; c.sample_clamp_indirect=4
    sc.render.film_transparent=True; sc.render.use_persistent_data=True; sc.render.resolution_percentage=pct; sc.view_settings.view_transform='Standard'
    sc.view_layers[0].use_pass_z=True; im=sc.render.image_settings; im.media_type='MULTI_LAYER_IMAGE'; im.file_format='OPEN_EXR_MULTILAYER'; im.color_depth='32'; im.exr_codec='ZIP'
    F=[]
    for r in fr.split(','): a,_,b=r.partition('-'); a,_,st=a.partition(':'); F+=range(int(a),int(b or a)+1)
    for f in F:
        q=f'{W}/{out}/{f:05d}.z'
        if os.path.exists(q) and '-' in fr: continue
        t=time.time(); sc.frame_set(f+1); e=f'{W}/{out}/t{os.getpid()}.exr'; sc.render.filepath=e; bpy.ops.render.render(write_still=True)
        i=oiio.ImageInput.open(e); P={}; k=0
        while i.seek_subimage(k,0):
            sp=i.spec(); a=np.asarray(i.read_image(k,0,0,sp.nchannels,'float')).reshape(sp.height,sp.width,-1)
            for j,x in enumerate(sp.channelnames): P[(sp.getattribute('name') or '')+'|'+x]=a[...,j]
            k+=1
        i.close(); os.remove(e); g=lambda s:next(v for n,v in P.items() if n.endswith(s))
        z=np.minimum(g('Depth.Z')/.0254,60000); a=np.stack([g('Combined.R'),g('Combined.G'),g('Combined.B'),g('Combined.A'),z],-1).clip(-65000,65000).astype('f2')
        b=np.array(a.shape,'<i4').tobytes()+zlib.compress(a.tobytes(),1); open(q+'.part','wb').write(b); os.replace(q+'.part',q); say(f,round(time.time()-t,1),len(b)>>20)
except BaseException:
    import traceback; say(traceback.format_exc())
log.close()
