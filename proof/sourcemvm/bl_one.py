"""Gun, map and effects in one scene. -- <out> <first> <last> [step=n] [shots=<file>] [settings=<file>]   Settings: settings.py"""
import bpy,sys,os,time
h=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[h,os.path.join(os.environ.get('SOURCEMVM',h),'src/Python/blender')]
from blender_take_preview import enable_optix
import one_scene,steady_light,settings
a=sys.argv[sys.argv.index('--')+1:]; out,first,last=a[0],int(a[1]),int(a[2]); opt=dict(x.split('=',1) for x in a[3:]); q=settings.load(opt.get('settings')); os.makedirs(out,exist_ok=True); enable_optix()
main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); last=min(last,main.frame_end); FP=bpy.data.scenes['First-person models']
if q['gun']['on']:
    if q['gun']['custom']:
        import custom_gun; cg=q['gun']['custom']; custom_gun.DESIGNS[cg](next(o for o in FP.objects if o.type=='MESH' and o.name.startswith('weapon') and custom_gun.ON.get(cg,'') in o.name))
    steady_light.fix(q['light']['smooth'])
    if not q['light']['floor']:   # the walls around the gun light it, so the spot of floor light is not needed
        for o in FP.objects:
            if o.type=='MESH' and steady_light.COL in o:
                for cb,c in steady_light.fcurves(o):
                    if steady_light.COL in c.data_path: cb.fcurves.remove(c)
                o[steady_light.COL]=(0.,0.,0.)
    one_scene.join(q['gun']['shrink'])
    if 'shots' in opt:
        import shots; shots.add(opt['shots'],bpy.data.objects['Gun space'],q['flash'],q['flash_light'],q['casing'])
        import hits; hits.add(opt['shots'],bpy.data.objects['Gun space'],q['tracer'],q['blood'])
E_=main.collection.children.get('Effects')
for c in (E_.children_recursive if E_ else []):
    print('ONE effects',c.name,len(c.all_objects)); n=c.name.lower()
    for k in('smoke','fire'):
        if k in n and not q[k]['on']: c.hide_render=True
for m in {x for o in (E_.all_objects if E_ else []) if 'mvm_smoke_color' in o for x in o.data.materials if x}:
    for n in m.node_tree.nodes:
        if n.bl_idname=='ShaderNodeVolumePrincipled':
            for k in('Color','Emission Color'):
                if n.inputs[k].is_linked: print('ONE smoke',k,'is driven, left alone'); continue
                v=n.inputs[k].default_value; g=.2126*v[0]+.7152*v[1]+.0722*v[2]; old=[round(x,2) for x in v[:3]]; n.inputs[k].default_value=(*[min(1,q['smoke']['bright']*(g*(1-q['smoke']['tint'])*w+v[i]*q['smoke']['tint'])) for i,w in enumerate(q['smoke']['color'])],1); print('ONE smoke',k,old,'->',[round(x,2) for x in n.inputs[k].default_value[:3]])
P_=next((c for c in (E_.children_recursive if E_ else []) if c.name=='Source 2 particles'),None); done=0
for m in {x for o in (P_.all_objects if P_ else []) if o.type=='MESH' for x in o.data.materials if x}:   # smoke wisps have the team colour fixed in their shader
    for n in m.node_tree.nodes:
        for i in (n.inputs if n.bl_idname=='ShaderNodeVectorMath' else []):
            if not i.is_linked and i.type=='VECTOR' and max(abs(a-b) for a,b in zip(i.default_value,(.52,.34,.18)))<.005:
                v=tuple(i.default_value); g=.2126*v[0]+.7152*v[1]+.0722*v[2]; i.default_value=[g*(1-q['smoke']['tint'])*w+x*q['smoke']['tint'] for x,w in zip(v,q['smoke']['color'])]; done+=1
print('ONE smoke wisps recoloured',done)
s=main; c=s.cycles; r=s.render; r.engine='CYCLES'; print('ONE cycles as imported: bounces',c.max_bounces,c.diffuse_bounces,c.glossy_bounces,c.volume_bounces,c.transparent_max_bounces,'clamp',c.sample_clamp_indirect)
c.device='GPU'; c.samples=q['render']['samples']; c.use_denoising=q['render']['denoise']; c.denoiser='OPTIX'; c.denoising_use_gpu=True; c.diffuse_bounces=q['light']['bounces']; r.resolution_percentage=q['render']['percent']; r.use_persistent_data=True; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGB'
if q['render']['textures']: r.use_simplify=True; c.texture_limit_render=str(q['render']['textures'])
print('ONE colour',s.view_settings.view_transform,s.view_settings.look,s.view_settings.exposure)
if s.view_settings.view_transform=='AgX': s.view_settings.view_transform='Standard'
t=s.compositing_node_group; L=[x for x in t.nodes if x.bl_idname=='CompositorNodeRLayers']; fg=next(x for x in L if x.scene!=main); bg=next(x for x in L if x.scene==main)
nx=bg.outputs['Image'].links[0].to_node; t.links.new((bg if nx.bl_idname=='CompositorNodeAlphaOver' else nx).outputs['Image'],next(x for x in t.nodes if x.bl_idname=='NodeGroupOutput').inputs['Image']); t.nodes.remove(fg)
for f in range(first,last+1,int(opt.get('step',1))):
    r.filepath=f'{out}/{f:04d}.png'
    if os.path.exists(r.filepath): continue
    b=time.time(); s.frame_set(f); bpy.ops.render.render(write_still=True,scene=s.name); print('RENDERED',f,'%.1fs'%(time.time()-b),flush=True)
