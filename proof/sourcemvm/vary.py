"""Try values on one loaded clip, without building it again for each. -- <out> <shots> <settings> <plan.json>
Plan: [[frame, name, {"gun": x, "bounces": n, "density": x, "sky": x, "fill": x, "glossy": n}, [left, right, bottom, top] or null], ...]; optional "look": [name:x:y ...]"""
import bpy,sys,os,json,time
h=os.path.dirname(os.path.abspath(__file__)); MV=os.environ['SOURCEMVM']; sys.path[:0]=[h,os.path.join(MV,'src/Python/blender')]
import graphics_card
import recording,settings,steady_light,probe_light
out,shots,st,plan=sys.argv[sys.argv.index('--')+1:][:4]; plan=json.load(open(plan)); q=settings.load(st); graphics_card.enable()
LOCAL=dict(game='C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo',cache=MV+'/cache',source2viewer=os.environ['LOCALAPPDATA']+'/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe')
recording.finish(q,shots,LOCAL,os.environ.get('EXTRAS')); s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); c=s.cycles; r=s.render; r.engine='CYCLES'; c.device='GPU'; c.samples=q['render']['samples']; c.use_denoising=True; c.denoiser='OPENIMAGEDENOISE'; c.denoising_prefilter='FAST'; c.denoising_use_gpu=True; r.resolution_percentage=q['render']['percent']; r.use_persistent_data=True; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGB'; r.use_simplify=True; c.texture_limit_render=str(q['render']['textures'] or 'OFF')
print('INFO bounces',{k:getattr(c,k) for k in dir(c) if 'bounce' in k},'clamp',c.sample_clamp_indirect,'caustics',c.caustics_reflective,'fast gi',c.use_fast_gi)
if os.environ.get('SAVE'): bpy.ops.wm.save_as_mainfile(filepath=os.environ['SAVE'],copy=True,compress=True); print('INFO saved')
if os.environ.get('BACK'):   # what the camera sees behind the gun in the stand-in, in CS2's own colour there; the light stays as it was
    bc=[float(x) for x in os.environ['BACK'].split(',')]; T=s.world.node_tree; N=T.nodes; o_=next(n for n in N if n.type=='OUTPUT_WORLD'); old=o_.inputs[0].links[0].from_socket; b_=N.new('ShaderNodeBackground'); b_.inputs[0].default_value=(*bc,1); mx=N.new('ShaderNodeMixShader'); lp=N.new('ShaderNodeLightPath'); T.links.new(lp.outputs['Is Camera Ray'],mx.inputs[0]); T.links.new(old,mx.inputs[1]); T.links.new(b_.outputs[0],mx.inputs[2]); T.links.new(mx.outputs[0],o_.inputs[0])
    for o in s.objects:
        if o.type=='MESH' and max(o.dimensions)>50 and o.dimensions.z<.01: o.visible_camera=False
G=[(o,[cu for _,cu in steady_light.fcurves(o) if steady_light.COL in cu.data_path or 'source_probe' in cu.data_path]) for o in probe_light.GUN]; print('INFO gun parts',[(o.name,[round(cu.evaluate(plan[0][0]),3) for cu in F]) for o,F in G])
S=[(x,n,x.outputs[0].default_value) for m in bpy.data.materials if m.node_tree for x in m.node_tree.nodes for l,n in (('Smoke density','density'),('Skylight','sky'),('Ambient fill','fill')) if x.label==l and x.bl_idname=='ShaderNodeValue']; print('INFO smoke dials',[(n,round(v,3)) for _,n,v in S])
VOL=[(n,tuple(n.inputs['Color'].default_value),tuple(n.inputs['Emission Color'].default_value)) for m in bpy.data.materials if m.node_tree and any(x.label=='Smoke density' for x in m.node_tree.nodes) for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeVolumePrincipled']; print('INFO volumes',VOL)
ED=[(x,(x.inputs[1].default_value,x.inputs[2].default_value)) for m in bpy.data.materials if m.node_tree for x in m.node_tree.nodes if x.label=='Smoke edge']; print('INFO smoke edges',len(ED))
base={id(cu):[k.co[1] for k in cu.keyframe_points] for _,F in G for cu in F}; os.makedirs(out,exist_ok=True); g0=c.glossy_bounces
look=plan.pop() if isinstance(plan[-1],dict) else None
for f,name,v,b in plan:
    t=time.time(); s.frame_set(f)
    for o,F in G:
        for cu in F:
            for k,y in zip(cu.keyframe_points,base[id(cu)]): k.co[1]=y*v.get('gun',1)
            cu.update()
    for x,y in ED: x.inputs[1].default_value,x.inputs[2].default_value=v.get('edge',y)
    for x,n,y in S: x.outputs[0].default_value=y*v.get(n,1)
    for n,c0,e0 in VOL:
        n.inputs['Color'].default_value=(*(v['scatter'] if 'scatter' in v else c0[:3]),1); n.inputs['Emission Color'].default_value=(*[min(1,x*y) for x,y in zip(e0[:3],v.get('glow',[1,1,1]))],1); n.inputs['Anisotropy'].default_value=v.get('aniso',0.)
    c.glossy_bounces=v.get('glossy',g0); c.diffuse_bounces=v.get('bounces',q['light']['bounces']); r.use_border=bool(b); r.use_crop_to_border=bool(b)
    if b: r.border_min_x,r.border_max_x,r.border_min_y,r.border_max_y=b
    s.frame_set(f); r.filepath=f'{out}/{f:04d}-{name}.png'; bpy.ops.render.render(write_still=True,scene=s.name); print('INFO RENDERED',f,name,'%.1fs'%(time.time()-t),flush=True)
if look:
    sys.argv=[sys.argv[0],'--',str(look['frame']),'full',*look['points']]; src=open(os.path.join(h,'pick.py')).read().replace("for q in a[1:]:","for q in [x for x in a[1:] if ':' in x]:"); exec(compile(src,'pick','exec'),dict(__name__='pick'))
