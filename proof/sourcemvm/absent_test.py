"""Run in Blender: parts of other game modes go, the same model elsewhere stays."""
import bpy,sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import absent
from mathutils import Vector
E='''====1====
StartDisabled                  true
targetname                     "[PR#]props.2v2"
origin                         [ 100.0, -20.5, 3.0 ]
model                          resource_name:"models/a/door_001.vmdl"

====2====
StartDisabled                  false
origin                         [ 0.0, 0.0, 0.0 ]
model                          resource_name:"models/a/door_001.vmdl"

====3====
StartDisabled                  true
origin                         [ 1e-05, 5.0, 0.0 ]
targetname                     "[PR#]brush.blocker"
model                          resource_name:"maps/x/entities/brush_blocker_2_7.vmdl"

====4====
startdisabled                  "1"
classname                      "point_thing"
'''
P=absent.disabled(E); assert [p[0] for p in P]==['door_001','brush_blocker_2_7'],P; assert P[0][1]==(100.,-20.5,3.)
place=lambda v:Vector((v[1],-v[0],v[2]))*.0254; bpy.ops.wm.read_factory_settings(use_empty=True)
def add(n,at,parent=False):
    o=bpy.data.objects.new(n,bpy.data.meshes.new(n)); bpy.context.scene.collection.objects.link(o); t=o
    if parent: t=bpy.data.objects.new('root',None); bpy.context.scene.collection.objects.link(t); o.parent=t
    t.location=place(at); return n
gone=[add('door_001.door_001_body_lod0',(100,-20.5,3),True),add('door_001.001',(100,-20.5,3)),add('brush_blocker_2_7.hammer_mesh_0',(0,5,0))]
stay=[add('door_001.door_001_body_lod0.001',(0,0,0)),add('door_001_big.x',(100,-20.5,3)),add('brush_blocker_2_70.hammer_mesh_0',(0,5,0))]
f=absent.take_out(P,place); left={o.name for o in bpy.data.objects if o.type=='MESH'}; assert f=={0,1} and left==set(stay),(f,left); print('absent: all passed')
