"""What a picture point shows: every surface along the ray and how its material is built. -- <frame> <name:x:y> ..."""
import bpy,sys
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); s.frame_set(int(a[0])); C=s.camera; dg=bpy.context.evaluated_depsgraph_get(); k=C.data.sensor_width/(2*C.data.lens); seen=set()
def dump(m):
    print('INFO   MAT',m.name,'users',m.users,'props',{x:(str(m[x])[:80]) for x in m.keys()})
    for n in m.node_tree.nodes:
        if n.bl_idname in('NodeReroute','NodeFrame'): continue
        i=[(x.name,(tuple(round(v,3) for v in x.default_value) if hasattr(x.default_value,'__len__') else round(x.default_value,3)) if not x.is_linked and hasattr(x,'default_value') and not isinstance(x.default_value,str) else '<-'+x.links[0].from_node.name if x.is_linked else '') for x in n.inputs][:7]
        print('INFO     ',n.bl_idname.replace('ShaderNode',''),n.name,n.label,getattr(n,'operation','') or getattr(n,'blend_type',''),(n.image.name[:50],tuple(n.image.size)) if getattr(n,'image',None) else '',i if len(m.node_tree.nodes)<60 else '')
for q in a[1:]:
    n,x,y=q.split(':'); d=(C.matrix_world.to_quaternion()@Vector(((2*float(x)-1)*k,(1-2*float(y))*k*9/16,-1))).normalized(); o=C.matrix_world.translation.copy(); t=0
    for _ in range(6):
        ok,p,nn,i,ob,mx=s.ray_cast(dg,o,d)
        if not ok: break
        t+=(p-o).length; e=ob.evaluated_get(dg); m=e.material_slots[e.data.polygons[i].material_index].material if e.type=='MESH' and e.material_slots and i<len(e.data.polygons) else None
        print('INFO',n,round(t,1),ob.name[:70],m and m.name,'facing %.2f'%nn.dot(d),[c.name for c in ob.users_collection][:2]); o=p+d*.002; t+=.002
        if m and m.name not in seen and 'full' in a: seen.add(m.name); dump(m)
        elif m: seen.add(m.name)
print('INFO SEEN',sorted(seen))
