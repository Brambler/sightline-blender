"""Impacts on the small bit of map the bullets of a take hit, through that take's own camera. -- <wall.json prefix> <out> <first bullet> <count> <frames,...> [settings json]"""
import bpy,sys,os,json,math,time
h=os.path.dirname(os.path.abspath(__file__)); MV=os.environ['SOURCEMVM']; sys.path[:0]=[h,MV+'/src/Python/blender']
import impacts,settings
from mathutils import Matrix,Vector
pre,out,b0,n,frames,*rest=sys.argv[sys.argv.index('--')+1:]; b0,n=int(b0),int(n); D=json.load(open(pre+'.json')); T=json.load(open(pre+'-tris.json')); U=.0254; Q=settings.merge(json.loads(rest[0]) if rest else None)
bpy.ops.wm.read_factory_settings(use_empty=True); s=bpy.context.scene; s.render.fps=64; K=D['camera']; s.frame_end=len(K); slow=D.get('slow',4)
S2B=Matrix(((U,0,0,0),(0,U,0,0),(0,0,U,0),(0,0,0,1)))   # the test keeps Source's axes, only the size changes
c=bpy.data.objects.new('cam',bpy.data.cameras.new('cam')); s.collection.objects.link(c); s.camera=c; c.data.sensor_width=36; c.data.lens=18*K[0]['projection'][0]; c.data.clip_start=.01; c.rotation_mode='QUATERNION'
for i,k in enumerate(K): m=Matrix([k['view'][j*4:j*4+4] for j in range(4)]).inverted(); c.location=m.translation*U; c.rotation_quaternion=m.to_quaternion(); c.keyframe_insert('location',frame=i+1); c.keyframe_insert('rotation_quaternion',frame=i+1)
col=json.loads(os.environ.get('WALL','[0.3,0.33,0.36]')); lit=float(os.environ.get('LIT','1')); me=bpy.data.meshes.new('w'); me.from_pydata([Vector(v)*U for t in T for v in t],[],[(3*i,3*i+1,3*i+2) for i in range(len(T))]); w=bpy.data.objects.new(os.environ.get('NAME','metal wall'),me); s.collection.objects.link(w); m=bpy.data.materials.new(os.environ.get('NAME','metal wall')); m.use_nodes=True; p=next(x for x in m.node_tree.nodes if x.bl_idname=='ShaderNodeBsdfPrincipled'); p.inputs['Base Color'].default_value=(*col,1); p.inputs['Roughness'].default_value=.6; me.materials.append(m)
W=bpy.data.worlds.new('w'); s.world=W; W.use_nodes=True; next(x for x in W.node_tree.nodes if x.bl_idname=='ShaderNodeBackground').inputs[1].default_value=lit; next(x for x in W.node_tree.nodes if x.bl_idname=='ShaderNodeBackground').inputs[0].default_value=(1,1,1,1)
B=[]
for b in D['bullets'][b0:b0+n]: a,y=[math.radians(x) for x in b['angles'][:2]]; B.append(dict(frame=b['near']+1,**{'from':[x*U for x in b['origin']]},dir=[math.cos(a)*math.cos(y),math.cos(a)*math.sin(y),-math.sin(a)]))
BL=[]
if os.environ.get('BLOOD'):   # the hits of a clip's shots file, moved to this camera's frames
    import hits; q=json.load(open(os.environ['BLOOD'])); o=int(os.environ.get('SHIFT','0')); X=json.load(open(os.environ['EXTRAS']))['bullets']
    for x in q['hits']:
        f=x['frame']+o; s.frame_set(f); eye,dr=hits.aim(c); r=hits.victim(eye,dr,x['players'],lambda p:Vector(p)*U); v=(r[1]-eye).normalized(); BL.append(dict(frame=f,at=r[1]-v*8*U,dir=v,fx=os.environ.get('FX','blood_impact_med'))); print('INFO blood',f,'%.1f degrees off, %.1f m'%(r[0],(r[1]-eye).length))
t=time.time(); L=dict(cli=os.environ['LOCALAPPDATA']+'/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe',pak='C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo/pak01_dir.vpk'); impacts.build(s,B,Q['impacts'],impacts.Files(os.environ['FXCACHE'],L['cli'],L['pak']),light=lambda p:[(lit,)*3]*6,slow=slow,blood=BL,W=dict(Q['blood'],**json.loads(os.environ.get('CLOUD','{}')),brightness=float(os.environ.get('BRIGHT',Q['blood']['brightness'])))); print('INFO built in %.1fs, bullets at frames'%(time.time()-t),[b['frame'] for b in B])
if os.environ.get('MARKS'): impacts.scorch(s,[dict(m,at=[x*U for x in m['at']]) for m in json.loads(os.environ['MARKS'])],Q['scorch'],impacts.Files(os.environ['FXCACHE'],L['cli'],L['pak']))
s.render.engine='CYCLES'; s.cycles.samples=24; s.cycles.use_denoising=False; s.render.resolution_x,s.render.resolution_y=960,540; s.view_settings.view_transform='Standard'
os.makedirs(out,exist_ok=True)
if os.environ.get('BOX'): r=s.render; r.resolution_x,r.resolution_y=1920,1080; r.use_border=r.use_crop_to_border=True; l,t_,R_,b_=map(float,os.environ['BOX'].split(',')); r.border_min_x,r.border_max_x,r.border_min_y,r.border_max_y=l,R_,1-b_,1-t_
for f in map(int,frames.split(',')): s.frame_set(f); s.render.filepath=f'{out}/{f:04d}.png'; bpy.ops.render.render(write_still=True); print('INFO frame',f)
