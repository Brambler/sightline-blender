"""Only the flash, through the gun's camera. -- <take> <shots json> <offset> <out> <frames> [settings json]"""
import bpy,sys,os,json,glob,math
h=os.path.dirname(os.path.abspath(__file__)); MV=os.environ['SOURCEMVM']; sys.path[:0]=[h,MV+'/src/Python/blender']
import flash_fx,impacts,settings
from mathutils import Matrix,Vector,Quaternion
t,sh,off,out,frames,*rest=sys.argv[sys.argv.index('--')+1:]; off=int(off); U=.0254; Q=settings.merge(json.loads(rest[0]) if rest else None); d=json.load(open(sh)); K=json.load(open(glob.glob(f'{MV}/takes/capture-{t}/*/camera.json')[0]))['frames']
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene; s.render.fps=64; s.frame_end=len(K); c=bpy.data.objects.new('cam',bpy.data.cameras.new('cam')); s.collection.objects.link(c); s.camera=c; W=math.tan(math.radians(30))*4/3; c.data.sensor_width=36; c.data.lens=18/W; c.data.clip_start=.01; c.rotation_mode='QUATERNION'
def view(f): m=Matrix([K[f-1]['view'][j*4:j*4+4] for j in range(4)]).inverted(); return Matrix.Translation(m.translation*U)@m.to_quaternion().to_matrix().to_4x4(),W
def muzzle(f):
    v=d['muzzle'][f-off-1] if 0<f-off<=len(d['muzzle']) else None
    return v and Matrix.Translation(Vector(v[:3])*U)@Quaternion((v[6],*v[3:6])).to_matrix().to_4x4()
def new(n,me): o=bpy.data.objects.new(n,me); s.collection.objects.link(o); return o
files=impacts.Files(os.environ['FXCACHE'],os.environ['LOCALAPPDATA']+'/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe','C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo/pak01_dir.vpk')
F=[int(x) for x in frames.split(',')]; flash_fx.add([(f+off,k) for f,k in d['shots'] if any(f+off<=x<f+off+8 for x in F)],muzzle,view,files,Q['impacts'],Q['flash']['cs2'],new,64)
s.render.engine='CYCLES'; s.cycles.samples=16; s.cycles.use_denoising=False; s.cycles.transparent_max_bounces=64; s.render.resolution_x,s.render.resolution_y=960,540; s.view_settings.view_transform='Standard'; w=bpy.data.worlds.new('w'); s.world=w; w.use_nodes=True; b=next(x for x in w.node_tree.nodes if x.bl_idname=='ShaderNodeBackground'); b.inputs[0].default_value=(*[float(os.environ.get('BACK','.15'))]*3,1); os.makedirs(out,exist_ok=True)
for f in F: m,_=view(f); c.matrix_world=m; s.frame_set(f); c.matrix_world=m; s.render.filepath=f'{out}/{f:04d}.png'; bpy.ops.render.render(write_still=True); print('INFO frame',f,'muzzle in view',tuple(round(x,3) for x in (m.inverted()@muzzle(f).translation)) if muzzle(f) else None)
