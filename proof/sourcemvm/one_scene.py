"""Put the first-person gun and arms into the map's own scene, so the map's light, smoke, fog, fire and depth of field reach them.
CS2 draws the gun with a narrower lens than the world. Here the gun is squeezed in depth, in front of the world's camera, by the
ratio of the two lenses: every point lands on the same pixel as before, and the gun stays short enough not to reach through walls."""
import bpy
from mathutils import Matrix
VIEW={}   # per frame: the gun camera's place and lens. Blender leaves that camera stale once the gun has moved to the map's scene.
def slope(c): d=c.data; return d.sensor_width/(2*d.lens)
def join(shrink=None):
    main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); v=bpy.data.scenes['First-person models']; C,V=main.camera,v.camera; N=main.frame_end
    A=bpy.data.objects.new('Gun lens',None); B=bpy.data.objects.new('Gun space',None); col=bpy.data.collections.new('First person in the map'); main.collection.children.link(col); [col.objects.link(o) for o in(A,B)]
    A.parent=C; B.parent=A; B.rotation_mode='QUATERNION'; last=None; K=[]
    for f in range(1,N+1):
        main.frame_set(f); v.frame_set(f); k=slope(C)/slope(V); K.append(k); VIEW[f]=(V.matrix_world.copy(),slope(V)); A.scale=(1,1,1/k) if shrink is None else (k*shrink,k*shrink,shrink); A.keyframe_insert('scale',frame=f)
        l,q,_=V.matrix_world.inverted().decompose()
        if last and last.dot(q)<0: q.negate()
        last=q.copy(); B.location=l; B.rotation_quaternion=q; B.keyframe_insert('location',frame=f); B.keyframe_insert('rotation_quaternion',frame=f)
    vm=v.collection.children['Viewmodel']; col.children.link(vm); S=set(vm.all_objects); n=0
    for o in S:
        if o.parent is None: o.parent=B; o.matrix_parent_inverse=Matrix(); n+=1
    C.data.clip_start=min(C.data.clip_start,.001); print('ONE scene: roots',n,'objects',len(S),'lens ratio %.3f-%.3f'%(min(K),max(K)),'shift',C.data.shift_x,V.data.shift_x,C.data.shift_y,V.data.shift_y); return S
def check(S,f=1):
    """The gun's vertices must land where the separate gun layer had them."""
    from bpy_extras.object_utils import world_to_camera_view as w
    main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); main.frame_set(f); dg=bpy.context.evaluated_depsgraph_get(); return {o.name:[tuple(w(main,main.camera,o.evaluated_get(dg).matrix_world@x.co)) for x in o.evaluated_get(dg).data.vertices[::200]] for o in S if o.type=='MESH' and not o.hide_render}
