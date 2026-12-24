"""Light the gun, players and props from the light samples CS2 stores through the map, on a scene that is already imported. SourceMVM's
importer dropped them all on newer maps (numbers written as text) and used the ground below instead: blue where the ground is blue.
A scene imported with the patched importer has them already. Call before one_scene.join."""
import bpy,json,glob,os,time,numpy as np
GUN=[]   # the parts steady() last worked on
def metadata(cache,name):
    for f in sorted(glob.glob(os.path.join(cache,'metadata','*.json')),key=os.path.getmtime,reverse=True):
        s=open(f,encoding='utf8').read(); i=s.find('{')
        if f'"map":"{name}"' in s[i:i+200] and 'light_probe_volume' in s: return json.loads(s[i:])   # other files of the same map hold no lights
def lit():
    from blender_take_lightprobes import PROBE_FACES
    return [o for o in bpy.data.scenes['First-person models'].objects if o.type=='MESH' and PROBE_FACES[0] in o]
def apply(local):
    from blender_take import SOURCE_TO_BLENDER,SOURCE_UNIT
    from blender_take_lightmaps import GROUND_LIGHT
    from blender_take_lightprobes import light_from_probes,load_probe_sampler
    from pathlib import Path
    if lit(): print('LIGHT samples already there'); return 0
    t=time.time(); s=next(x for x in bpy.data.scenes if 'mvm_demo_in_tick' in x); name=os.path.splitext(s.get('mvm_map_asset',''))[0]; pak=Path(str(local['game']))/'maps'/(name+'.vpk'); d=metadata(str(local['cache']),name)
    sampler=load_probe_sampler(d,pak,Path(str(local['source2viewer'])),Path(str(local['cache']))) if d and pak.exists() else None
    if not sampler: print('LIGHT no samples for',name); return 0
    old=bpy.context.window.scene; bpy.context.window.scene=s; V=bpy.data.scenes['First-person models'].collection.children.get('Viewmodel'); held=list(V.all_objects) if V else []
    models=[o for n in('Players','Weapons','Entities') for c in [s.collection.children.get(n)] if c for o in c.all_objects]; moving=set(models)|set(held); props=[o for o in bpy.data.objects if GROUND_LIGHT in o and o not in moving]
    back=SOURCE_TO_BLENDER.transposed()*(1/SOURCE_UNIT); N=s.frame_end; n=light_from_probes(s,sampler,props,models,range(1,N+1,max(1,N//240)),held,lambda p:tuple(back@p)); bpy.context.window.scene=old
    print('LIGHT samples on',n,'objects,',len(held),'first-person,',len(sampler.volumes),'volumes, %.0fs'%(time.time()-t),flush=True); return n
def steady(sigma=9,gain=1.):
    """Smooth the gun's light over time (it jumps where the map switches volume) and scale it."""
    from blender_take_lightprobes import PROBE_FACES
    import steady_light
    N=next(x for x in bpy.data.scenes if 'mvm_demo_in_tick' in x).frame_end; g=np.arange(-4*sigma,4*sigma+1); K=np.exp(-g*g/2/max(sigma,.01)**2); K/=K.sum(); O=lit(); GUN[:]=O; big=[0,0]
    for o in O:
        for name in PROBE_FACES:
            C={c.array_index:c for _,c in steady_light.fcurves(o) if c.data_path==f'["{name}"]'}; now=tuple(o[name])
            if not C: o[name]=tuple(x*gain for x in now); continue
            for c in C.values():
                raw=np.array([c.evaluate(f) for f in range(1,N+1)]); y=np.convolve(np.pad(raw,4*sigma,'edge'),K,'valid')*gain; big=[max(big[0],np.abs(np.diff(raw)).max()),max(big[1],np.abs(np.diff(y)).max())]
                k=c.keyframe_points; k.clear(); k.add(N); k.foreach_set('co',np.column_stack([np.arange(1,N+1),y]).ravel().astype('f4')); c.update()
    if O: print('LIGHT gun parts',len(O),'biggest step %.3f -> %.3f'%tuple(big),'first frame',[tuple(round(float(x),3) for x in O[0][n]) for n in PROBE_FACES])
    return len(O)
