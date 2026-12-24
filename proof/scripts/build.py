"""blender -b --python build.py -- <W>: import the cropped map, animate the camera, save proof.blend. Source -> Blender: (x,y,z) -> (y,-x,z)*0.0254 (glTF import maps (gx,gy,gz) -> (gx,-gz,gy))."""
import bpy,sys,json,math,time
from mathutils import Matrix,Vector
W=sys.argv[-1]; log=open(W+'/build.log','w')
def say(*a): print(*a,file=log,flush=True)
bpy.ops.wm.read_factory_settings(use_empty=True); t=time.time()
bpy.ops.import_scene.gltf(filepath=W+'/maptex/crop.gltf',import_shading='NORMALS')
say('import',round(time.time()-t,1),'objects',len(bpy.data.objects),'materials',len(bpy.data.materials),'images',len(bpy.data.images))
S=.0254; C=Matrix(((0,1,0),(-1,0,0),(0,0,1)))
cam=json.load(open(W+'/camera.json')); sc=bpy.context.scene
def make(name,frames):
    cd=bpy.data.cameras.new(name); o=bpy.data.objects.new(name,cd); sc.collection.objects.link(o); cd.sensor_fit='HORIZONTAL'; cd.clip_start=6.5*S; cd.clip_end=30000*S; o.rotation_mode='QUATERNION'; prev=None
    for i,f in enumerate(frames):
        p,y,r=(math.radians(f[k]) for k in('pitch','yaw','roll'))
        q=Matrix.Rotation(y,3,'Z')@Matrix.Rotation(p,3,'Y')@Matrix.Rotation(r,3,'X')
        fwd,left,up=(C@q.col[k] for k in range(3)); m=Matrix((-left,up,-fwd)).transposed()
        qn=m.to_quaternion(); 
        if prev and prev.dot(qn)<0: qn.negate()
        prev=qn; o.location=(C@Vector(f['pos']))*S; o.rotation_quaternion=qn
        cd.angle=2*math.atan(math.tan(math.radians(f['fov'])/2)*.75*16/9)
        o.keyframe_insert('location',frame=i+1); o.keyframe_insert('rotation_quaternion',frame=i+1); cd.keyframe_insert('lens',frame=i+1)
    for idb in (o,cd):
        a=idb.animation_data.action
        for l in a.layers:
            for s in l.strips:
                for b in s.channelbags:
                    for fc in b.fcurves:
                        for k in fc.keyframe_points: k.interpolation='LINEAR'
    return o
sc.camera=make('POV',cam['frames']); make('POV demo only',json.load(open(W+'/camera_demo.json'))['frames'])
sc.render.fps=60; sc.frame_start=1; sc.frame_end=len(cam['frames']); sc.render.resolution_x=1920; sc.render.resolution_y=1080
say('hfov',math.degrees(sc.camera.data.angle)); bpy.ops.wm.save_as_mainfile(filepath=W+'/proof.blend'); say('saved',round(time.time()-t,1)); log.close()
