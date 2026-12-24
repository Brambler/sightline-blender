"""Only the gun layer, graded as in the finished picture, without the map highlight lights that shine through walls. -- <out> <samples> <percent> <first> <last> [keep]"""
import bpy,sys,os,time
h=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[h,os.path.join(h,'src/Python/blender')]
from blender_take_preview import enable_optix
import steady_cam
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; n,pc,first,last=map(int,a[1:5]); os.makedirs(out,exist_ok=True); steady_cam.fix(); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); s=bpy.data.scenes['First-person models']; k=0
if 'keep' not in a:
    for o in [o for o in s.objects if o.type=='LIGHT' and 'light_barn highlight' in o.name]:
        for c in [s.collection,*s.collection.children_recursive]:
            if o.name in c.objects and c.name=='Viewmodel lighting': c.objects.unlink(o); k+=1
print('STEADY lights removed',k,'left',[o.name for o in s.objects if o.type=='LIGHT'])
hold=next((int(x[5:]) for x in a if x.startswith('hold=')),None)
if hold:   # light the gun by the ground sampled at this frame, for the crossfade in gun_fade.py
    main.frame_set(hold); s.frame_set(hold)
    for o in s.objects:
        if 'source_ground_light' in o:
            v=tuple(o['source_ground_light']); act=o.animation_data.action
            for l in act.layers:
                for st in l.strips:
                    for cb in st.channelbags:
                        for c in [c for c in cb.fcurves if 'source_ground_light' in c.data_path]: cb.fcurves.remove(c)
            o['source_ground_light']=v; print('STEADY hold',o.name,[round(x,4) for x in v])
t=main.compositing_node_group.copy(); rl=next(x for x in t.nodes if x.bl_idname=='CompositorNodeRLayers' and x.scene==s); w=next(x for x in t.nodes if x.bl_idname=='CompositorNodeRLayers' and x.scene==main)
g=rl.outputs['Image'].links[0].to_node; o=next(x for x in t.nodes if x.bl_idname=='NodeGroupOutput'); t.links.new(g.outputs['Image'],o.inputs['Image']); t.nodes.remove(w); s.compositing_node_group=t; s.render.use_compositing=True; s.render.use_sequencer=False
for x in('view_transform','look','exposure','gamma'): setattr(s.view_settings,x,getattr(main.view_settings,x))
r=s.render; r.engine='CYCLES'; s.cycles.device='GPU'; s.cycles.samples=n; s.cycles.use_denoising=True; s.cycles.denoiser='OPTIX'; s.cycles.denoising_use_gpu=True; r.resolution_percentage=pc; r.use_persistent_data=True; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGBA'; r.image_settings.color_depth='16'
b=time.time()
for f in range(first,last+1):
    main.frame_set(f); s.frame_set(f); r.filepath=f'{out}/{f:04d}.png'
    if os.path.exists(r.filepath): continue
    bpy.ops.render.render(write_still=True,scene=s.name)
print('RENDERED %d-%d in %.0fs'%(first,last,time.time()-b))
