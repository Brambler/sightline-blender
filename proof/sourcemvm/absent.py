"""Takes out map parts that aren't there in a normal match. CS2 keeps the walls, doors and props of its other modes (Wingman, Retakes) in the
same map file, marked "start disabled", and a script switches them on. The importer draws them all: on Nuke a second roll-up door stood in
the open garage. A recording of one of those modes needs them: set map.absent_parts to false for it."""
import bpy,os,re,subprocess
def disabled(text):
    """Entities with a model that start disabled: (model's name without folder, place in Source units, name the map gives them)."""
    out=[]
    for b in re.split(r'\n====\d+====\s*\n',text):
        d={k.lower():v.strip().strip('"') for k,v in re.findall(r'^([\w.]+)[ \t]+(.*)$',b,re.M)}; m=re.search(r'([^/"]+)\.vmdl',d.get('model','')); at=re.findall(r'-?[\d.]+(?:e-?\d+)?',d.get('origin',''))
        if m and len(at)==3 and d.get('startdisabled') in('true','1'): out.append((m[1],tuple(map(float,at)),d.get('targetname','')))
    return out
def same(model,name):
    """Whether a Blender object's name is this model's: rollup_door.rollup_door_body, silo_door.002, never rollup_door_2."""
    return name==model or name.startswith(model+'.')
def take_out(parts,place,near=.02):
    """place: Source position to Blender's. Returns the parts found. A model that is also used elsewhere only goes where it is disabled."""
    bpy.context.view_layer.update(); found=set(); gone=[]
    for o in bpy.data.objects:
        if o.type!='MESH': continue
        for i,(m,at,_) in enumerate(parts):
            if same(m,o.name) and (o.matrix_world.translation-place(at)).length<near: found.add(i); gone.append(o); break
    for o in gone: bpy.data.objects.remove(o)
    return found
def apply(cli,vpk,folder,place):
    name=os.path.splitext(os.path.basename(vpk))[0]; e=f'maps/{name}/entities/default_ents.vents'; f=os.path.join(folder,e)
    if not os.path.exists(f) or os.path.getmtime(f)<os.path.getmtime(vpk): os.makedirs(folder,exist_ok=True); subprocess.run([cli,'-i',vpk,'-o',folder,'-d','-f',e+'_c'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=600)
    if not os.path.exists(f): print('ONE WARNING the map\'s list of parts could not be read: parts of other game modes may show'); return
    parts=disabled(open(f,encoding='utf8',errors='replace').read()); found=take_out(parts,place); print('ONE parts of other game modes taken out:',len(found),'of',len(parts),"(the rest aren't in the scene)",sorted({parts[i][0] for i in found}))
