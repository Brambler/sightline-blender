"""Takes out map parts that aren't there in a normal match. CS2 keeps the walls, doors and props of its other modes (Wingman, Retakes) in the
same map file, marked "start disabled", and a script switches them on. The importer draws them all: on Nuke a second roll-up door stood in
the open garage. Some maps also switch parts during a normal round; those stay in. A match of four players or
fewer keeps them all. From the CS2 to Blender proof (its absent.py)."""
import os,re,subprocess,tempfile
OTHER=re.compile(r'2v2|^brush\.blocker|^retake\b')   # the names Valve gives these parts, seen on Nuke, Inferno, Mirage, Overpass, Vertigo and Cobblestone
def disabled(text):
    """Entities with a model that start disabled, as (model's name without folder, place in Source units, the map's name for it), in two lists: those of
    other modes, and those that may show in a normal match (named otherwise, or something in the map switches them on: a shutter's remains once it breaks)."""
    out,stay=[],[]; on=[x.replace('[PR#]','') for x in re.findall(r'(?m)^@\S+[ \t]+(?:\S+=\S+[ \t]+)*(?:Enable|Toggle|TurnOn|EnableDraw)[ \t]+(\S+)',text)]
    for b in re.split(r'\n====\d+====\s*\n',text):
        d={k.lower():v.strip().strip('"') for k,v in re.findall(r'^([\w.]+)[ \t]+(.*)$',b,re.M)}; m=re.search(r'([^/"]+)\.vmdl',d.get('model','')); at=re.findall(r'-?[\d.]+(?:e-?\d+)?',d.get('origin','')); n=d.get('targetname','').replace('[PR#]','')
        if m and len(at)==3 and d.get('startdisabled') in('true','1'): (out if OTHER.search(n) and not any(n==x or x.endswith('*') and n.startswith(x[:-1]) for x in on) else stay).append((m[1],tuple(map(float,at)),n))
    return out,stay
def same(model,name):
    """Whether a Blender object's name is this model's: rollup_door.rollup_door_body, silo_door.002, never rollup_door_2."""
    return name==model or name.startswith(model+'.')
def take_out(parts,place,near=.02):
    """place: Source position to Blender's. Returns the parts found. A model that is also used elsewhere only goes where it is disabled."""
    import bpy; bpy.context.view_layer.update(); found=set(); gone=[]
    for o in bpy.data.objects:
        if o.type!='MESH': continue
        for i,(m,at,_) in enumerate(parts):
            if same(m,o.name) and (o.matrix_world.translation-place(at)).length<near: found.add(i); gone.append(o); break
    for o in gone: bpy.data.objects.remove(o)
    return found
def convert(command,folder,name,seconds):
    """Have the game's file `name` made in `folder`, whole or not at all: a converter may be stopped halfway. Says whether it is there."""
    os.makedirs(folder,exist_ok=True); to=os.path.join(folder,name)
    with tempfile.TemporaryDirectory(dir=folder,prefix='part-',ignore_cleanup_errors=True) as part:
        try: subprocess.run([*command,'-o',part],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=seconds,check=True)
        except (OSError,subprocess.SubprocessError): return False
        if not os.path.exists(made:=os.path.join(part,name)): return False
        os.makedirs(os.path.dirname(to),exist_ok=True); os.replace(made,to); return True
def listing(cli,vpk,folder):
    """The map's own list of its parts, as text; None if it can't be read. Made once and again when the game updates the map."""
    name=os.path.splitext(os.path.basename(vpk))[0]; e=f'maps/{name}/entities/default_ents.vents'; f=os.path.join(folder,e)
    if not os.path.exists(f) or os.path.getmtime(f)<os.path.getmtime(vpk):
        if not convert([cli,'-i',vpk,'-d','-f',e+'_c'],folder,e,600): return None
    return open(f,encoding='utf8',errors='replace').read() if os.path.exists(f) else None
def apply(cli,vpk,folder,place):
    text=listing(cli,vpk,folder)
    if text is None: print('ONE WARNING the map\'s list of parts could not be read: parts of other game modes may show'); return
    parts,stay=disabled(text); found=take_out(parts,place); print('ONE parts of other game modes taken out:',len(found),'of',len(parts),"(the rest aren't in the scene)",sorted(f'{parts[i][2]}: {parts[i][0]}' for i in found))
    if stay: print('ONE parts marked off but left in, as a normal match may show them:',len(stay),sorted({f'{n or "no name"}: {m}' for m,_,n in stay}))
def leave_out(shot,local):
    """For any kind of shot, in metres. shot: shot.json. local: this PC's paths."""
    if len(shot['players'])<=4: print('ONE Wingman: the map keeps its parts for it'); return
    import numpy as np
    from mathutils import Vector
    from .coords import to_blender
    apply(str(local['source2viewer']),os.path.join(str(local['game']),'maps',shot['map']+'.vpk'),os.path.join(str(local['cache']),'map-fixes'),lambda at:Vector(to_blender(np.array(at,float))))
