"""Only the gun layer, graded as in the finished picture, without the map highlight lights that shine through walls. -- <out> <samples> <percent> <first> <last> [keep]"""
import bpy,sys,os,time
h=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[h,os.path.join(os.environ.get('SOURCEMVM',h),'src/Python/blender')]
from blender_take_preview import enable_optix
import steady_cam
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; n,pc,first,last=map(int,a[1:5]); os.makedirs(out,exist_ok=True); 'oldcam' in a and steady_cam.fix(); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); s=bpy.data.scenes['First-person models']; k=0
if 'keep' not in a:
    for o in [o for o in s.objects if o.type=='LIGHT' and 'light_barn highlight' in o.name]:
        for c in [s.collection,*s.collection.children_recursive]:
            if o.name in c.objects and c.name=='Viewmodel lighting': c.objects.unlink(o); k+=1
print('STEADY lights removed',k,'left',sum(o.type=='LIGHT' for o in s.objects))
cg=next((x[7:] for x in a if x.startswith('custom=')),None)
if cg:
    import custom_gun
    print('STEADY custom',cg,custom_gun.DESIGNS[cg](next(o for o in s.objects if o.type=='MESH' and o.name.startswith('weapon') and custom_gun.ON.get(cg,'') in o.name)).name)
if 'rawlight' not in a:
    import steady_light; steady_light.fix(); v=next((x[4:] for x in a if x.startswith('vis=')),None); v and (steady_light.surround(os.path.join(h,'bl','pano-'+v),os.path.join(h,'fx','vis-'+v+'.npz')) if 'around' in a else steady_light.shade(os.path.join(h,'fx','vis-'+v+'.npz')))
t=main.compositing_node_group.copy(); rl=next(x for x in t.nodes if x.bl_idname=='CompositorNodeRLayers' and x.scene==s); w=next(x for x in t.nodes if x.bl_idname=='CompositorNodeRLayers' and x.scene==main)
g=rl.outputs['Image'].links[0].to_node; o=next(x for x in t.nodes if x.bl_idname=='NodeGroupOutput'); t.links.new(g.outputs['Image'],o.inputs['Image']); t.nodes.remove(w); s.compositing_node_group=t; s.render.use_compositing=True; s.render.use_sequencer=False
for x in('view_transform','look','exposure','gamma'): setattr(s.view_settings,x,getattr(main.view_settings,x))
r=s.render; r.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=n; s.cycles.use_denoising=True; s.cycles.denoiser='OPTIX'; s.cycles.denoising_use_gpu=True; r.resolution_percentage=pc; r.use_persistent_data=True; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGBA'; r.image_settings.color_depth='16'
b=time.time()
step=next((int(x[5:]) for x in a if x.startswith('step=')),1)
for f in range(first,last+1,step):
    main.frame_set(f); s.frame_set(f); r.filepath=f'{out}/{f:04d}.png'
    if os.path.exists(r.filepath): continue
    if 'rawlight' not in a: [e(f) for e in steady_light.EACH]
    bpy.ops.render.render(write_still=True,scene=s.name)
print('RENDERED %d-%d in %.0fs'%(first,last,time.time()-b))
