"""Smaller pictures for the map's ordinary surfaces only: baked light, gun, hands and effects keep their full size, which Blender's own texture limit can't do.
<ordinary/light,...>, for example 1024/4096: writes scene-1024-4096.blend beside the open scene, with the baked light at most the second number, and fit.json, the list for fit_pictures.py, which makes the smaller files."""
import bpy,sys,os,json,struct
sizes=[tuple(map(int,x.split('/'))) for x in sys.argv[sys.argv.index('--')+1].split(',')]; here=os.path.dirname(bpy.data.filepath); s=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s)
def pics(tree,seen):
    if tree is None or tree in seen: return set()
    seen.add(tree); R={n.image for n in tree.nodes if getattr(n,'image',None)}
    for n in tree.nodes:
        if getattr(n,'node_tree',None): R|=pics(n.node_tree,seen)
    return R
keep=set(); why={}
def hold(I,w):
    for i in I: keep.add(i); why.setdefault(i,w)
for c in('Gun','Effects','First-person models','First person in the map'):
    if c in bpy.data.collections:
        for o in bpy.data.collections[c].all_objects:
            for m in o.material_slots: m.material and hold(pics(m.material.node_tree,set()),'gun or effect')
for g in bpy.data.node_groups:
    if 'irradiance' in g.name.lower() or 'baked' in g.name.lower() or 'light' in g.name.lower(): hold(pics(g,set()),'baked light')
for w in bpy.data.worlds: hold(pics(w.node_tree,set()),'sky')
def size(p):
    h=open(p,'rb').read(24); return struct.unpack('>II',h[16:24]) if h[:4]==b'\x89PNG' else None
jobs=[]; use={}; big=[]
for i in bpy.data.images:
    if i.source!='FILE' or not i.filepath: continue
    p=bpy.path.abspath(i.filepath); z=size(p) if os.path.isfile(p) else None
    if not z: hold([i],'not a png'); continue
    if i in keep: max(z)>1024 and big.append((why[i],z)); continue
    use[i]=(p,z)
light=[(i,bpy.path.abspath(i.filepath),max(i.size)) for i in keep if why[i]=='baked light' and i.source=='FILE' and i.filepath and max(i.size)>1024]; print('INFO baked light',[(os.path.splitext(p)[1],z) for _,p,z in light])
print('INFO kept whole',len(keep),'large ones',sorted(big,key=lambda b:-b[1][0])[:30]); print('INFO ordinary',len(use),'over 2048:',[(i.name[:40],z) for i,(p,z) in use.items() if max(z)>2048])
s.cycles.texture_limit_render='OFF'; s.cycles.texture_limit='OFF'; bpy.context.preferences.filepaths.save_version=0; bpy.context.window.scene=s
for m,g in sizes:
    for i,p,z in light:
        if z>g: f=f'textures-{g}/'+os.path.basename(p); jobs.append((p,os.path.join(here,f),g)); i.filepath=i.filepath_raw='//'+f
        else: i.filepath=i.filepath_raw='//textures/'+os.path.basename(p)
    for i,(p,z) in use.items():
        if max(z)>m: f=f'textures-{m}/'+os.path.basename(p); jobs.append((p,os.path.join(here,f),m)); i.filepath=i.filepath_raw='//'+f
        else: i.filepath=i.filepath_raw='//textures/'+os.path.basename(p)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(here,f'scene-{m}-{g}.blend'),copy=True,compress=True,relative_remap=False)
json.dump(sorted(set(jobs)),open(os.path.join(here,'fit.json'),'w')); print('INFO pictures to make smaller',len(set(jobs)))
