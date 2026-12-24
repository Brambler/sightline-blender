"""blender proof.blend --python plain.py -- W frames engine camname: plain textured look + Z pass, saved as npz + png."""
import bpy,sys,time,numpy as np,os
W,fr,cam=sys.argv[-3:]; log=open(W+'/plain.log','w')
def say(*a): print(*a,file=log,flush=True)
try:
    import OpenImageIO as oiio
    sc=bpy.context.scene; sc.camera=bpy.data.objects[cam]; tag='demo' if 'demo' in cam else 'cs2'
    sc.render.engine='CYCLES'; p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='OPTIX'; p.get_devices()
    for d in p.devices: d.use=d.type=='OPTIX'
    say([(d.name,d.type,d.use) for d in p.devices]); sc.cycles.device='GPU'; sc.cycles.samples=24; sc.cycles.use_denoising=True; sc.cycles.pixel_filter_type='BOX'; sc.cycles.filter_width=1.0
    sc.cycles.transparent_max_bounces=16; sc.cycles.max_bounces=3
    w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=(.75,.85,1,1); w.node_tree.nodes['Background'].inputs[1].default_value=1.1
    l=bpy.data.lights.new('sun','SUN'); l.energy=3; l.angle=.01; o=bpy.data.objects.new('sun',l); sc.collection.objects.link(o); o.rotation_euler=(.7,.2,.6)
    sc.view_settings.view_transform='Standard'
    vl=sc.view_layers[0]; vl.use_pass_z=True; im=sc.render.image_settings
    try: im.media_type='MULTI_LAYER_IMAGE'
    except Exception as e: say(e)
    im.file_format='OPEN_EXR_MULTILAYER'; im.color_depth='32'; im.exr_codec='ZIP'
    os.makedirs(W+'/bl',exist_ok=True)
    for f in map(int,fr.split(',')):
        t=time.time(); sc.frame_set(f+1); sc.render.filepath=f'{W}/bl/{tag}{f:05d}.exr'; bpy.ops.render.render(write_still=True)
        i=oiio.ImageInput.open(sc.render.filepath); P={}; k=0
        while i.seek_subimage(k,0):
            sp=i.spec(); a=np.asarray(i.read_image(k,0,0,sp.nchannels,'float')).reshape(sp.height,sp.width,-1)
            for j,x in enumerate(sp.channelnames): P[(sp.getattribute('name') or '')+'|'+x]=a[...,j]
            k+=1
        i.close(); n=list(P)
        def ch(s): return next(P[x] for x in n if x.endswith(s))
        say(n); z=next(P[x] for x in n if 'Depth' in x or x.endswith('Z')); rgb=np.stack([next(P[x] for x in n if x.endswith(c) and (x[-2] in '.|')) for c in 'RGB'],-1)
        s=np.clip(rgb,0,1); s=np.where(s<=.0031308,s*12.92,1.055*s**(1/2.4)-.055)
        np.savez(f'{W}/bl/{tag}{f:05d}.npz',z=z.astype('f4'),rgb=(s*255+.5).astype('u1')); say(f,n,round(time.time()-t,1),float(np.median(z)))
except BaseException:
    import traceback; say(traceback.format_exc())
log.close()
