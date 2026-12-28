"""The shine of the map's own lamps on metal, floors, gun and gloves. CS2 stores what most lamps light, and also paints them as bright rectangles into the pictures
its surfaces reflect (`bakespeculartocubemaps` in the map's list of parts). SourceMVM's importer adds shine for the few lamps the game works out live, so indoors metal
was dull. Here each such lamp is a glowing rectangle that only reflections see: the light it gives on walls is in the stored light already.
Size: `bakespeculartocubemaps_size`, or `size_params` for light_rect. Both are half widths: a light_rect also lists candelas and nits, and their ratio is the area of the doubled sides.
Glow: the importer's own rule is that a white surface facing the lamp shows S/d^2 (S = colour * 2^brightness * (100 + near)^2). A flat lamp of area A that does this glows pi*S/A.
Its back can't be seen from nearby (BACK: from, to, in metres). CS2 takes those pictures from inside the room, below the lamps, so the ceiling right above a lamp never mirrors it; here that gave a large
white patch. Hidden from everywhere, the ceiling's ribs lose the bright lines they get from lamps further off.
Two lamps in one place (on Nuke a bluish and a warm one, over a whole row of windows) become one that glows as both. As two rectangles only one of them would be seen, and which one is up to the
graphics card: a bolt's top was blue with OptiX and yellowish with CUDA. As both together it is white, as in CS2."""
import os,re,math
NAME='Lamp shine'; BACK=(1.,2.); FLAT=1e-3     # FLAT: Source units
def _n(v): return [float(x) for x in re.findall(r'-?\d+\.?\d*(?:e-?\d+)?',v or '')]
def lamps(text):
    """[(origin, angles, half width, half height, near, strength, srgb or kelvin)] of the lamps the map paints into its reflections."""
    out=[]
    for b in re.split(r'(?m)^====\d+====\s*$',text):
        d={k.lower():v.strip().strip('"') for k,v in re.findall(r'^([\w.]+)[ \t]+(.*)$',b,re.M)}; k=d.get('classname')
        if k not in('light_barn','light_rect') or d.get('directlight')!='1' or d.get('bakespeculartocubemaps') not in('1','true') or d.get('enabled') in('false','0'): continue
        p=_n(d.get('size_params')); s=_n(d.get('bakespeculartocubemaps_size')) if k=='light_barn' else p; at=_n(d.get('origin')); an=_n(d.get('angles'))
        if len(p)<3 or len(s)<2 or min(s[:2])<=0 or len(at)!=3 or len(an)!=3: continue
        near=1/p[2] if k=='light_barn' and p[2]>0 else 0.
        out.append((at,an,s[0],s[1],near,2**float(d.get('brightness') or 0)*float(d.get('brightnessscale') or 1)*float(d.get('bakespeculartocubemaps_scale') or 1),float(d.get('colortemperature') or 6600) if d.get('colormode')=='1' else [c/255 for c in _n(d.get('color'))[:3]]))
    return out
def glow(hx,hy,near,strength): return math.pi*strength*(100+near)**2/(4*hx*hy)
def together(rects):
    """rects: [(corners, colour, glow)]. Those that lie in the same place and face the same way become one that glows as all of them. The same place: each corner is by one of the
    other, in the same order around it, less than a hundredth of the lamp's longer side away, and in its plane."""
    out=[]
    for q,c,g in rects:
        for k,(p,d,h) in enumerate(out):
            a,b=[[p[i][j]-p[0][j] for j in range(3)] for i in(1,3)]; n=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]; long=max(math.hypot(*a),math.hypot(*b))
            if any(all(math.dist(x,y)<.01*long and abs(sum((x[j]-y[j])*n[j] for j in range(3)))<FLAT*math.hypot(*n) for x,y in zip(p,q[r:]+q[:r])) for r in range(4)):
                both=[x*h+y*g for x,y in zip(d,c)]; most=max(both); out[k]=(p,tuple(round(x/most,3) for x in both) if most else d,round(most,2)); break
        else: out.append((q,c,g))
    return out
def add(scene,text,place,basis,kelvin,scale=1.):
    """place: Source position to Blender's; basis, kelvin: the importer's own. Returns rectangles added and lamp housings taken out of reflections."""
    import bpy; from mathutils import Vector
    L=lamps(text)
    if not L or NAME in bpy.data.collections: return 0,0
    C=bpy.data.collections.new(NAME); scene.collection.children.link(C); at=[]; mats={}
    rects=[]
    for o,an,hx,hy,near,s,c in L:
        f,r,u=basis(an); lin=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in (kelvin(c) if isinstance(c,float) else c)]; at.append(place(o))
        rects.append(([[o[i]+a*hx*r[i]+b*hy*u[i] for i in range(3)] for a,b in((-1,-1),(1,-1),(1,1),(-1,1))],tuple(round(x,3) for x in lin),round(glow(hx,hy,near,s)*scale,2)))
    rects=together(rects)
    for q,*key in rects:
        key=tuple(key)
        if key not in mats:
            m=mats[key]=bpy.data.materials.new(NAME); m.use_nodes=True; t=m.node_tree; t.nodes.clear(); e=t.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value=(*key[0],1); e.inputs[1].default_value=key[1]; w=t.nodes.new('ShaderNodeOutputMaterial'); g=t.nodes.new('ShaderNodeNewGeometry'); b=t.nodes.new('ShaderNodeBsdfTransparent'); x=t.nodes.new('ShaderNodeMixShader'); lp=t.nodes.new('ShaderNodeLightPath'); fa=t.nodes.new('ShaderNodeMapRange'); fa.interpolation_type='SMOOTHSTEP'; [setattr(fa.inputs[k],'default_value',v) for k,v in(('From Min',BACK[0]),('From Max',BACK[1]),('To Min',1.),('To Max',0.))]; t.links.new(lp.outputs['Ray Length'],fa.inputs['Value']); hide=t.nodes.new('ShaderNodeMath'); hide.operation='MULTIPLY'; t.links.new(g.outputs['Backfacing'],hide.inputs[0]); t.links.new(fa.outputs[0],hide.inputs[1]); t.links.new(hide.outputs[0],x.inputs[0]); t.links.new(e.outputs[0],x.inputs[1]); t.links.new(b.outputs[0],x.inputs[2]); t.links.new(x.outputs[0],w.inputs[0])
        me=bpy.data.meshes.new(NAME); me.from_pydata([tuple(place(p)) for p in q],[],[(0,1,2,3)]); me.materials.append(mats[key]); x=bpy.data.objects.new(NAME,me); C.objects.link(x)
        x.visible_camera=x.visible_diffuse=x.visible_transmission=x.visible_volume_scatter=x.visible_shadow=False
    k=0   # the housing would hide its lamp from the ceiling above; the game's reflections know no such thing
    for o in scene.objects:
        if o.type!='MESH' or o.name.startswith(NAME) or max(o.dimensions)>2.6 or not o.visible_glossy: continue
        I=o.matrix_world.inverted_safe(); lo,hi=o.bound_box[0],o.bound_box[6]; pad=.06/max(1e-6,max(abs(v) for v in o.scale))
        if any(all(lo[i]-pad<=q[i]<=hi[i]+pad for i in range(3)) for q in (I@Vector(p) for p in at)): o.visible_glossy=False; k+=1
    return len(rects),k
