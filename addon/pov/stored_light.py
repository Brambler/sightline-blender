"""Uses the light CS2 stores in the map once, and gives it the sun's shine. Only touches what is lit by stored light: a scene without it is left as it is.
once: walls lit by stored light glow in Blender, and even with 0 bounces Blender lets a glowing wall light the next surface one time. The stored light
 already holds that bounce, so shade came out up to 1.5 times CS2. Here the glow is dark to diffuse rays, and Blender no longer treats walls as lamps.
sun_shine: the importer keeps the sun off those walls, because their stored light has it. That took the sun's shine away too. A second sun gives them that alone."""
import bpy
GROUPS=('Source baked irradiance','Source ground irradiance','Source probe irradiance'); LABEL='Stored light once'; SUN='Sun shine on stored light'
def lit(tree): return any(n.bl_idname=='ShaderNodeGroup' and n.node_tree and n.node_tree.name.startswith(GROUPS) for n in tree.nodes)
def once():
    n=0
    for g in bpy.data.node_groups:
        if g.bl_idname!='ShaderNodeTree' or not g.name.startswith(GROUPS) or any(x.label==LABEL for x in g.nodes): continue
        o=next((x for x in g.nodes if x.bl_idname=='NodeGroupOutput' and x.is_active_output),None); s=o.inputs.get('Irradiance') if o else None
        if s is None or not s.is_linked: continue
        was=s.links[0].from_socket; N=g.nodes.new; L=g.links.new; p=N('ShaderNodeLightPath'); seen=p.outputs['Is Diffuse Ray']
        if 'Is Volume Scatter Ray' in p.outputs:   # smoke has its own stand-in for the light around it
            a=N('ShaderNodeMath'); a.operation='MAXIMUM'; L(seen,a.inputs[0]); L(p.outputs['Is Volume Scatter Ray'],a.inputs[1]); seen=a.outputs[0]; a.location=(o.location.x-360,o.location.y-260)
        i=N('ShaderNodeMath'); i.operation='SUBTRACT'; i.inputs[0].default_value=1.; L(seen,i.inputs[1]); m=N('ShaderNodeVectorMath'); m.operation='SCALE'; m.label=LABEL; L(was,m.inputs[0]); L(i.outputs[0],m.inputs['Scale']); L(m.outputs[0],s)
        for x,dx,dy in((p,-540,-260),(i,-200,-260),(m,-40,-120)): x.location=(o.location.x+dx,o.location.y+dy)
        n+=1
    k=0
    for m in bpy.data.materials:
        if m.node_tree and not m.library and lit(m.node_tree): m.cycles.emission_sampling='NONE'; k+=1
    return n,k
def sun_shine(scene):
    """Only for what the first sun is told to leave alone, so nothing gets the shine twice."""
    if SUN in bpy.data.objects: return 0
    sun=max((o for o in scene.objects if o.type=='LIGHT' and o.data.type=='SUN' and not o.hide_render and o.light_linking.receiver_collection and not o.name.startswith('Room light on smoke')),key=lambda o:o.data.energy,default=None)
    if sun is None: return 0
    kept=sun.light_linking.receiver_collection; off=[o for o,l in zip(kept.objects,kept.collection_objects) if l.light_linking.link_state=='EXCLUDE']
    if not off: return 0
    o=sun.copy(); o.data=sun.data.copy(); o.name=o.data.name=SUN; sun.users_collection[0].objects.link(o)
    c=bpy.data.collections.new(SUN); [c.objects.link(x) for x in off]
    for l in c.collection_objects: l.light_linking.link_state='INCLUDE'
    o.light_linking.receiver_collection=c; o.visible_diffuse=o.visible_transmission=o.visible_volume_scatter=False; return len(off)
def apply(scene,Q):
    n=once() if Q['once'] else (0,0); k=sun_shine(scene) if Q['sun_shine'] else 0; print('LIGHT stored light counted once: groups',n[0],'materials',n[1],'| sun shine added to',k,'meshes'); return n,k
