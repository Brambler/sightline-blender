"""Sun shadows from what moves and what the map's light bake left out (players, weapons, cables, unbaked props) on the baked map.
SourceMVM has its own for Blender's other renderer, through a node Cycles does not have. Here every sunlit spot looks towards the sun
with a Raycast node (Blender 5.1 or newer) and loses its baked sunlight when the first thing it meets is marked as casting. Fences and gratings
are cards with a picture of the wire: there the ray also asks where on the card it struck, and the picture says wire or hole."""
import bpy,numpy as np
MARK='casts_sun'; WHERE='sun_uv'; LABEL='Baked direct sunlight'
def cutout(m):
    """Leaves, fences: see-through by a picture's alpha. The ray would meet the whole card, so they are left out."""
    for n in (m.node_tree.nodes if m and m.node_tree else []):
        if n.bl_idname=='ShaderNodeBsdfPrincipled' and (n.inputs['Alpha'].is_linked or n.inputs['Alpha'].default_value<.999 or n.inputs['Transmission Weight'].default_value>0): return True
        if n.bl_idname=='ShaderNodeEmission' and n.outputs[0].is_linked or n.bl_idname.startswith('ShaderNodeVolume'): return True
        if n.bl_idname=='ShaderNodeMixShader' and any(l.from_node.bl_idname=='ShaderNodeBsdfTransparent' for i in n.inputs[1:] for l in i.links) and n.inputs[0].is_linked:
            todo=[n.inputs[0].links[0]]; seen=set()
            while todo:
                l=todo.pop(); f=l.from_node
                if f.bl_idname=='ShaderNodeTexImage': return True
                if f not in seen: seen.add(f); todo+=[x for i in f.inputs for x in i.links]
    return False
def picture(m,names):
    """The picture whose alpha cuts out a fence, grating or railing (names), laid on by the mesh's own UV map; else None."""
    if not any(k in m.name.lower() for k in names): return None
    todo=[l for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeBsdfPrincipled' for l in n.inputs['Alpha'].links]+[l for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeMixShader' and any(k.from_node.bl_idname=='ShaderNodeBsdfTransparent' for i in n.inputs[1:] for k in i.links) for l in n.inputs[0].links]; seen=set()
    while todo:
        l=todo.pop(0); n=l.from_node
        if n.bl_idname=='ShaderNodeTexImage' and l.from_socket.name=='Alpha' and n.image: return n.image if not n.inputs['Vector'].is_linked or n.inputs['Vector'].links[0].from_node.bl_idname in('ShaderNodeUVMap','ShaderNodeTexCoord') else None
        if n not in seen: seen.add(n); todo+=[x for i in n.inputs for x in i.links]
def mark(objects,names=()):
    """Every face gets 1 (casts), 0 (doesn't) or 2 and up: the number of the picture that cuts it out. Returns (meshes, left out, pictures)."""
    done=skipped=0; seen=set(); K={}; P=[]; V={}
    def value(m):
        if not cutout(m): return 1.
        i=picture(m,names) if m and names else None
        if i is None: return 0.
        if i not in P: P.append(i)
        return 2.+P.index(i)
    for o in objects:
        me=o.data
        if me.name in seen: continue
        seen.add(me.name); ok=[K[m] if m in K else K.setdefault(m,value(m)) for m in me.materials] or [1.]
        if not any(ok): skipped+=1; continue
        a=me.attributes.get(MARK) or me.attributes.new(MARK,'FLOAT','FACE')
        if len(set(ok))==1: a.data.foreach_set('value',[ok[0]]*len(me.polygons))
        else: x=[0]*len(me.polygons); me.polygons.foreach_get('material_index',x); a.data.foreach_set('value',[float(ok[min(i,len(ok)-1)]) for i in x])
        if max(ok)>1 and me.uv_layers:
            u=np.zeros(len(me.loops)*2,'f'); (next((l for l in me.uv_layers if l.active_render),None) or me.uv_layers[0]).data.foreach_get('uv',u); w=me.attributes.get(WHERE) or me.attributes.new(WHERE,'FLOAT_VECTOR','CORNER'); w.data.foreach_set('vector',np.c_[u.reshape(-1,2),np.zeros(len(me.loops))].astype('f').ravel())
        done+=1
    return done,skipped,P
def casters(scene,Q):
    C=lambda n:[o for c in scene.collection.children_recursive if c.name==n for o in c.all_objects if o.type=='MESH']
    from blender_take_lightmaps import FACE_MASK
    out=[]
    if Q['players']: out+=[o for c in bpy.data.collections if c.name.startswith('Replayed shadow casters') for o in c.objects if o.type=='MESH']
    if Q['cables']: out+=C('Cables')
    if Q['props']: out+=[o for o in C('Static props') if FACE_MASK not in o.data.attributes]
    if Q['world']:   # the map itself: its own bake is coarse, CS2 draws these sharp too
        got=set(out); no=('sky','decal','overlay','effect','first person','viewmodel','smoke','volume','impact','scorch','flash','gun'); where={}
        for c in scene.collection.children_recursive:
            for o in c.objects: where.setdefault(o,[]).append(c.name.lower())
        new=[o for o in scene.objects if o.type=='MESH' and o not in got and FACE_MASK in o.data.attributes and not any(k in ' '.join(where.get(o,[])+[o.name.lower()]) for k in no)]; out+=new; print('LIGHT the map casts its own sun shadows:',len(new),'meshes')
    return out
def edge(tree,lo,hi):
    """The bake only says roughly where the sun reaches; the ray draws the edge."""
    v=next((n for n in tree.nodes if n.label=='Baked sunlight visibility'),None)
    if v is None: return
    out=[l.to_socket for l in v.outputs[0].links]; m=tree.nodes.new('ShaderNodeMapRange'); m.interpolation_type='SMOOTHSTEP'; m.label='Rough sunlight'; m.location=(v.location.x+60,v.location.y-170); m.inputs[1].default_value=lo; m.inputs[2].default_value=hi; tree.links.new(v.outputs[0],m.inputs[0]); [tree.links.new(m.outputs[0],s) for s in out]
def wire(tree,towards,reach,lift,pictures=(),through=3):
    """Multiply the baked sunlight by what the ray says. Ray inputs must be linked: an unlinked direction means the surface's normal."""
    d=next((n for n in tree.nodes if n.label==LABEL),None)
    if d is None or not d.inputs['Scale'].is_linked or tree.get(MARK): return False
    N=tree.nodes.new; L=tree.links.new; x,y=d.location; was=d.inputs['Scale'].links[0].from_socket
    g=N('ShaderNodeNewGeometry'); up=N('ShaderNodeVectorMath'); up.operation='SCALE'; up.inputs['Scale'].default_value=lift; L(g.outputs['True Normal'],up.inputs[0])
    at=N('ShaderNodeVectorMath'); at.operation='ADD'; L(g.outputs['Position'],at.inputs[0]); L(up.outputs[0],at.inputs[1])
    to=N('ShaderNodeCombineXYZ'); [setattr(to.inputs[i],'default_value',v) for i,v in enumerate(towards)]
    E=[]
    def two(op,p,q,c=None):
        n=N('ShaderNodeMath'); n.operation=op; E.append(n); L(p,n.inputs[0]); L(q,n.inputs[1]) if hasattr(q,'links') else setattr(n.inputs[1],'default_value',q); c is None or setattr(n.inputs[2],'default_value',c); return n.outputs[0]
    def ray(start):
        """How much of the sun the first thing in the way takes (0 to 1), and the ray itself."""
        r=N('ShaderNodeRaycast'); r.label='Sun shadows'; E.append(r); r.inputs['Length'].default_value=reach; L(start,r.inputs['Position']); L(to.outputs[0],r.inputs['Direction']); r.sample_attribute_items.new('FLOAT',MARK); pictures and r.sample_attribute_items.new('VECTOR',WHERE); [setattr(i,'default_value',i.name) for i in r.inputs if i.type=='STRING']
        a=r.outputs[MARK]
        if pictures:   # 1 for a solid face; for a cut-out one what its own picture says
            t=two('COMPARE',a,1.,.25)
            for k,p in enumerate(pictures): z=N('ShaderNodeTexImage'); z.image=p; z.label='Cut-out for the sun'; E.append(z); L(r.outputs[WHERE],z.inputs['Vector']); t=two('ADD',t,two('MULTIPLY',two('COMPARE',a,2.+k,.25),z.outputs['Alpha']))
            a=t
        return two('MULTIPLY',r.outputs['Is Hit'],a),r
    dark,r=ray(at.outputs[0]); hit=None
    for _ in range(through if pictures else 0):   # through a hole in the fence and on: what stands behind it, a pole or the next card, counts too. Only through
        # fences: past the sky's own cards the ray would meet the far scenery, and everything would be in the shade
        on=N('ShaderNodeVectorMath'); on.operation='MULTIPLY_ADD'; E.append(on); L(to.outputs[0],on.inputs[0]); on.inputs[1].default_value=(lift,)*3; L(r.outputs['Hit Position'],on.inputs[2]); hit=two('MULTIPLY',r.outputs['Is Hit'],two('GREATER_THAN',r.outputs[MARK],1.5)) if hit is None else two('MULTIPLY',hit,two('GREATER_THAN',r.outputs[MARK],1.5)); more,r=ray(on.outputs[0]); dark=two('MAXIMUM',dark,two('MULTIPLY',hit,more))
    i=N('ShaderNodeMath'); i.operation='SUBTRACT'; i.use_clamp=True; i.inputs[0].default_value=1; L(dark,i.inputs[1])
    m=N('ShaderNodeMath'); m.operation='MULTIPLY'; m.label='Sun past players and props'; L(was,m.inputs[0]); L(i.outputs[0],m.inputs[1]); L(m.outputs[0],d.inputs['Scale']); tree[MARK]=True
    for k,n in enumerate((g,up,at,to,i,m)): n.location=(x-1500+k*170,y-900)
    for k,n in enumerate(E): n.location=(x-1500+k%30*170,y-1250-k//30*320)
    return True
def apply(scene,Q):
    T=[t for t in bpy.data.node_groups if t.bl_idname=='ShaderNodeTree' and any(n.label==LABEL for n in t.nodes)]
    if not T: print('LIGHT sun shadows: no baked sunlight here'); return 0
    if not hasattr(bpy.types,'ShaderNodeRaycast'): print('LIGHT sun shadows need Blender 5.1 or newer; left out'); return 0
    n=next(n for n in T[0].nodes if n.label=='Angle to authored sunlight'); towards=tuple(n.inputs[1].default_value)
    d,s,P=mark(casters(scene,Q),Q.get('cutouts',())); w=sum(wire(t,towards,Q['reach'],Q['lift'],P,Q.get('through',3)) for t in T); Q['world'] and [edge(t,*Q['edge']) for t in T]; print('LIGHT sun shadows: meshes',d,'see-through left out',s,'groups',w,'fence and grating pictures',len(P)); return d
