"""The same frames with different noise removal, from one loaded scene: <out folder> <frame,...> <variant,...>"""
import bpy,sys,os,time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import graphics_card
out,frames,names=sys.argv[sys.argv.index('--')+1:][:3]; graphics_card.enable(); s=bpy.context.scene; r=s.render; c=s.cycles; r.use_persistent_data=True; print('INFO now',c.denoiser,c.denoising_input_passes,c.denoising_prefilter,c.denoising_quality,'samples',c.samples)
V=dict(optix=dict(),oidn=dict(denoiser='OPENIMAGEDENOISE',denoising_use_gpu=True,denoising_input_passes='RGB_ALBEDO_NORMAL',denoising_prefilter='ACCURATE',denoising_quality='HIGH'),fast=dict(denoiser='OPENIMAGEDENOISE',denoising_use_gpu=True,denoising_input_passes='RGB_ALBEDO_NORMAL',denoising_prefilter='FAST',denoising_quality='HIGH'),raw=dict(denoiser='OPENIMAGEDENOISE',denoising_use_gpu=True,denoising_input_passes='RGB_ALBEDO_NORMAL',denoising_prefilter='NONE',denoising_quality='HIGH'),off=dict(use_denoising=False))
base={k:getattr(c,k) for v in V.values() for k in v}
for f in map(int,frames.split(',')):
    s.frame_set(f)
    for n in names.split(','):
        for k,v in {**base,**V[n]}.items():
            try: setattr(c,k,v)
            except Exception as e: k!='denoising_use_gpu' and print('INFO skipped',n,k,str(e)[:80])
        t=time.time(); r.filepath=f'{out}/{f:04d}-{n}.png'; bpy.ops.render.render(write_still=True,scene=s.name); print('INFO RENDERED',f,n,'%.1fs'%(time.time()-t),flush=True)
