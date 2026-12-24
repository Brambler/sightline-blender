"""Lets the map have bounced light while the gun and hands do without. CS2's light samples on the gun already hold the light from the walls, so
bounces would count it twice, and Blender has one bounce setting for the whole scene. Here every surface looks at where a diffuse ray came from:
one that started within `reach` metres of the camera came from the gun, and finds black."""
import bpy
def group(reach):
    g=bpy.data.node_groups.get('Dark for the gun') or bpy.data.node_groups.new('Dark for the gun','ShaderNodeTree')
    if g.nodes: return g
    g.interface.new_socket('Shader',in_out='INPUT',socket_type='NodeSocketShader'); g.interface.new_socket('Shader',in_out='OUTPUT',socket_type='NodeSocketShader'); N=lambda t:g.nodes.new(t); L=g.links.new
    i=N('NodeGroupInput'); o=N('NodeGroupOutput'); G=N('ShaderNodeNewGeometry'); P=N('ShaderNodeLightPath'); out=lambda n,k:n.outputs[k]
    def cam(kind,s): v=N('ShaderNodeVectorTransform'); v.vector_type=kind; v.convert_from='WORLD'; v.convert_to='CAMERA'; L(s,v.inputs[0]); return v.outputs[0]
    s=N('ShaderNodeVectorMath'); s.operation='SCALE'; L(cam('VECTOR',out(G,'Incoming')),s.inputs[0]); L(out(P,'Ray Length'),s.inputs['Scale']); a=N('ShaderNodeVectorMath'); a.operation='ADD'; L(cam('POINT',out(G,'Position')),a.inputs[0]); L(s.outputs[0],a.inputs[1])
    l=N('ShaderNodeVectorMath'); l.operation='LENGTH'; L(a.outputs[0],l.inputs[0]); c=N('ShaderNodeMath'); c.operation='LESS_THAN'; c.inputs[1].default_value=reach; L(l.outputs['Value'],c.inputs[0])
    m=N('ShaderNodeMath'); m.operation='MULTIPLY'; L(c.outputs[0],m.inputs[0]); L(out(P,'Is Diffuse Ray'),m.inputs[1]); e=N('ShaderNodeEmission'); e.inputs['Strength'].default_value=0.
    x=N('ShaderNodeMixShader'); L(m.outputs[0],x.inputs[0]); L(i.outputs[0],x.inputs[1]); L(e.outputs[0],x.inputs[2]); L(x.outputs[0],o.inputs[0]); return g
def apply(reach=1.2):
    g=group(reach); n=0
    for m in bpy.data.materials:
        for o in (m.node_tree.nodes if m.node_tree and not m.library else []):
            if o.bl_idname=='ShaderNodeOutputMaterial' and o.inputs['Surface'].is_linked:
                s=o.inputs['Surface'].links[0].from_socket
                if s.node.type=='GROUP' and s.node.node_tree==g: continue
                q=m.node_tree.nodes.new('ShaderNodeGroup'); q.node_tree=g; m.node_tree.links.new(s,q.inputs[0]); m.node_tree.links.new(q.outputs[0],o.inputs['Surface']); n+=1
    return n
