"""Only the blast, through the take's camera. -- <take> <blast frame> <x,y,z> <slow> <out> <frames> [explosion settings json]"""
import bpy,sys,os,json,glob,math
h=os.path.dirname(os.path.abspath(__file__)); MV=os.environ['SOURCEMVM']; sys.path[:0]=[h,MV+'/src/Python/blender']
import explosion,impacts,settings
from mathutils import Matrix,Vector
t,f0,xyz,slow,out,frames,*rest=sys.argv[sys.argv.index('--')+1:]; U=.0254; Q=settings.merge({'explosion':json.loads(rest[0])} if rest else None); K=json.load(open(glob.glob(f'{MV}/takes/capture-{t}/*/camera.json')[0]))['frames']
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene; s.render.fps=64; s.frame_end=len(K); c=bpy.data.objects.new('cam',bpy.data.cameras.new('cam')); s.collection.objects.link(c); s.camera=c; c.data.sensor_width=36; c.data.lens=18*K[0]['projection'][0]; c.data.clip_start=.01; c.rotation_mode='QUATERNION'
for i,k in enumerate(K): m=Matrix([k['view'][j*4:j*4+4] for j in range(4)]).inverted(); c.location=m.translation*U; c.rotation_quaternion=m.to_quaternion(); c.keyframe_insert('location',frame=i+1); c.keyframe_insert('rotation_quaternion',frame=i+1)
files=impacts.Files(os.environ['FXCACHE'],os.environ['LOCALAPPDATA']+'/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe','C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo/pak01_dir.vpk')
F=[int(x) for x in frames.split(',')]; s.frame_end=max(F); explosion.add(s,[dict(frame=int(f0),at=[float(x)*U for x in xyz.split(',')])],files,Q['impacts'],Q['explosion'],slow=float(slow))
s.render.engine='CYCLES'; s.cycles.samples=16; s.cycles.use_denoising=False; s.render.resolution_x,s.render.resolution_y=640,360; s.view_settings.view_transform='Standard'; w=bpy.data.worlds.new('w'); s.world=w; w.use_nodes=True; b=next(x for x in w.node_tree.nodes if x.bl_idname=='ShaderNodeBackground'); b.inputs[0].default_value=(.3,.27,.23,1); os.makedirs(out,exist_ok=True)
for f in F: s.frame_set(f); s.render.filepath=f'{out}/{f:04d}.png'; bpy.ops.render.render(write_still=True); print('INFO frame',f)
