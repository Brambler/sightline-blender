"""From a SourceMVM recording to a finished Blender scene, in one step.
import_recording() runs SourceMVM's importer into the open file; finish() then puts back the map layers it leaves out, hangs the gun in the
map's scene and adds flash, casings, tracers and blood. Nothing is saved here. Settings: settings.py."""
import bpy,sys,os,json,collections,csv,math
h=os.path.dirname(os.path.abspath(__file__)); h in sys.path or sys.path.insert(0,h)
import one_scene,steady_light,settings
QUIET=('knife','bayonet','grenade','flashbang','molotov','decoy','c4','taser','healthshot')
def whose(shots,eyes,bullets,near=16.,turned=14.):
    """Who is being watched? The one whose shots have bullets that start at the camera's eye: a teammate beside it often fires the same gun. shots:
    (demo tick, user); eyes: demo tick -> (place, (down, left) in degrees); bullets: (tick, place, angles) from the demo. None: nobody's fit."""
    best=None
    for u in sorted({u for _,u in shots}):
        T=[t for t,x in shots if x==u]
        for off in range(-12,31):
            left=list(bullets); n=0; far=0.
            for t in T:
                if t not in eyes: continue
                at,look=eyes[t]; fit=[(math.dist(b[1],at),b) for b in left if abs(t-b[0]-off)<=1 and math.dist(b[1],at)<near and math.hypot(b[2][0]-look[0],((b[2][1]-look[1]+180)%360-180)*math.cos(math.radians(look[0])))<turned]
                if fit: d,b=min(fit); left.remove(b); n+=1; far+=d
            if n>=.5*len(T) and n and (best is None or (n/len(T)+min(n,5),-far/n)>best[0]): best=((n/len(T)+min(n,5),-far/n),u)
    return best and best[1]
def shots_of(take,first,last,out,extras=None):
    """The watched player's shots and hits, and the muzzle per frame, written to `out` without any IDs. Events carry another number than
    the camera does, so the demo's bullets tell who is watched; without them (`extras`) it is the one whose shots fit the gun in view."""
    S=[]; M=[]; H=[]; P={}; fit=collections.defaultdict(lambda:[0,0]); models={}; T=[]
    for l in open(os.path.join(str(take),'scene.jsonl'),encoding='utf8'):
        r=json.loads(l)
        for a in r.get('assets',[]):
            if isinstance(a,dict): models[a.get('index',a.get('id',len(models)))]=a.get('model','').lower()
        if not first<=r.get('tick',-1)<last: continue
        g=next((e for e in r['entities'] if e['role']=='viewWeapon'),None); M.append(g and g.get('muzzle')); f=len(M); name=models.get(g['asset'],'') if g else ''
        for e in r.get('events',[]):
            if e['kind']=='weapon_fire' and not any(k in e['weapon'] for k in QUIET):
                w=e['weapon'].replace('weapon_',''); k=w.split('_')[0]; S.append((f,w,e['userid'])); T.append((r['tick'],e['userid'])); fit[e['userid']][k.rstrip('0123456789') in name if len(k)>3 else k in name]+=1
            if e['kind']=='player_hurt' and e['weapon'] not in('inferno','hegrenade'): H.append((f,e['attacker'])); P[f]=[x['world'][:3] for x in r['entities'] if x['role']=='player']
    B=[(b['packet_tick'],b['origin'],b['angles']) for b in json.load(open(str(extras),encoding='utf8')).get('bullets',[])] if extras and os.path.exists(str(extras)) else []
    if B and S:
        eyes={}
        for r in csv.DictReader(open(os.path.join(str(take),'frames.csv'),encoding='utf8')): eyes.setdefault(int(r['demo_tick']),(tuple(float(r[k]) for k in('camera_x','camera_y','camera_z')),(float(r['pitch']),float(r['yaw']))))
        me=whose(T,eyes,B); print('ONE shots of',len(fit),'players; the watched one fired',sum(s[2]==me for s in S))
    else: best=max(fit,key=lambda u:(fit[u][1]/sum(fit[u]),fit[u][1]),default=None); me=best if best is not None and fit[best][1]/sum(fit[best])>.8 else None
    S=[s[:2] for s in S if me is not None and s[2]==me]; F={s[0] for s in S}; H=[dict(frame=f,players=P[f]) for f,u in H if u==me and f in F]; json.dump(dict(shots=S,hits=H,muzzle=M),open(str(out),'w')); return S,H
KINDS=dict(Casings=(),Smoke=('recorded smoke','explosion_child_smoke'),Fire=('recorded fire','explosions'),Impacts=('bullet impacts','scorch marks','tracers and blood'))
def arrange(main):
    """Sorts what a recording adds into two collections of the scene: Gun (gun, hands, sleeves, flash and its lamp) and Effects, with one collection
    in it per kind. Other effects the importer made keep their own place inside Effects. Objects keep their names and parents."""
    import bpy; top=main.collection.children; g=bpy.data.collections.get('First person in the map'); E=top.get('Effects')
    if g: g.name='Gun'
    if not E: E=bpy.data.collections.new('Effects'); top.link(E)
    K={}
    for k in KINDS: K[k]=bpy.data.collections.new(k); E.children.link(K[k]); K[k].name=k
    for c in [c for c in E.children if c not in K.values()]:
        k=next((k for k,w in KINDS.items() if any(c.name.lower().startswith(x) for x in w)),None)
        if k: E.children.unlink(c); K[k].children.link(c)
    for o in [o for o in (g.objects if g else []) if o.name.lower().startswith('casing')]: g.objects.unlink(o); K['Casings'].objects.link(o)
    return {c.name:len(c.all_objects) for c in ([g] if g else [])+list(K.values())}
def finish(q,shot_file,local,extras=None,journal=None,tell=None):
    """`local`: game (.../game/csgo), cache, source2viewer, and the folders map_fixes and impacts (world.fetched). `extras`: the demo's bullets and grenades (JSON). Returns what was built."""
    main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); FP=bpy.data.scenes['First-person models']
    if any(q['map'][k] for k in('tint_masks','second_layer','steam','metal','overlay_tint','no_tint','self_lit')):
        import map_fixes; bpy.context.window.scene=main; G=str(local['game']); M_=main.get('mvm_map_asset','')
        map_fixes.apply(q['map'],local['map_fixes'],str(local['source2viewer']),G+'/pak01_dir.vpk',[x for x in [G+'/maps/'+os.path.splitext(M_)[0]+'.vpk'] if os.path.exists(x)])
    lamps=bpy.data.collections.get('Stationary light highlights'); n=0   # the importer's lamps for shine only; Cycles ignores the way it says so, and they lit walls and smoke as well
    for o in (lamps.all_objects if lamps else []): o.visible_diffuse=o.visible_volume_scatter=o.visible_transmission=False; n+=1
    print('LIGHT lamps kept to highlights',n)
    # the lamps' shine (lamp_shine.py) is added by the worker, for every kind of shot
    if q['map']['doubled_cards']: import doubles; print('ONE doubled cards parted, could not move',doubles.part_all())   # the add-on's own doubles.py
    if q['sun_shadows']['on']: import sun_shadows; sun_shadows.apply(main,q['sun_shadows'])
    if q['gun']['on']:
        if q['gun']['custom']:
            import custom_gun; cg=q['gun']['custom']; custom_gun.DESIGNS[cg](next(o for o in FP.objects if o.type=='MESH' and o.name.startswith('weapon') and custom_gun.ON.get(cg,'') in o.name))
        import probe_light; q['light']['samples'] and probe_light.apply(local)
        if not probe_light.steady(q['light']['smooth'],q['light']['gun']): steady_light.fix(q['light']['smooth'],q['light']['gun'])
        one_scene.join(q['gun']['shrink'])
        if shot_file:
            tell and tell('Adding shots, hits and marks'); import shots; SH=shots.add(shot_file,bpy.data.objects['Gun space'],q['flash'],q['flash_light'],q['casing'],local,q['impacts'])
            import hits,impacts; landed=impacts.add(shot_file,q['impacts'],q['scorch'],local,extras,q['blood'],q['explosion']); hits.add(shot_file,bpy.data.objects['Gun space'],q['tracer'],q['blood'],landed,extras)
    cube_=None
    if journal and os.path.exists(journal) and q['fire']['on'] and q['fire']['cs2']:
        import fire,impacts,smoke_shape; cube_=impacts.light_at(local,main); fire.add(main,journal,impacts.Files(local['impacts'],local['source2viewer'],str(local['game'])+'/pak01_dir.vpk'),q['impacts'],q['fire'],extras,tell,smoke_shape.near_at(cube_,q['smoke']) if cube_ else None)
    E_=main.collection.children.get('Effects')
    for c in (E_.children_recursive if E_ else []):
        print('ONE effects',c.name,len(c.all_objects)); n=c.name.lower()
        for k in('smoke','fire'):
            if k in n and not q[k]['on']: c.hide_render=True
        if n.startswith('explosion_child_smoke') and not q['smoke']['wisps']: c.hide_render=True   # loose streaks CS2 doesn't show above the cloud
    import impacts; cube_=cube_ or impacts.light_at(local,main) if q['smoke']['local'] and E_ and any('mvm_smoke_color' in o for o in E_.all_objects) else None
    import smoke_shape; roofed=[]; SM={}   # a cloud's own material, and how open the sky above it is
    for o in (E_.all_objects if E_ else []):
        if 'mvm_smoke_color' in o:
            up_=smoke_shape.open_sky(main,o); near=smoke_shape.light_here(o,main,cube_,q['smoke']); print('ONE smoke',o.name,'sky above it %.2f'%up_,'light there',[round(float(x),2) for x in near[0]]); team=next((n.inputs['Color'].default_value[:3] for x in o.data.materials if x for n in x.node_tree.nodes if n.bl_idname=='ShaderNodeVolumePrincipled' and not n.inputs['Color'].is_linked),None); w_,own=smoke_shape.indoors(team,near[0],q['smoke']) if team else (0.,(1.,)*3); lum_=sum(a*b for a,b in zip(near[0],smoke_shape.LUM)); SM.update({x:(up_,near,w_,own) for x in o.data.materials if x}); q['smoke']['room']['on'] and 2*up_<1 and roofed.append((o,[a*(1-w_)+lum_*b*w_*q['smoke']['room']['lamplit'] for a,b in zip(near[0],own)]))
    if q['smoke']['pocket']: print('ONE smoke clear round the camera',sum(smoke_shape.pocket(m,main.camera,q['smoke']['pocket']) for m in SM))
    for m,(up_,near,w_,own) in SM.items():
        w=next((n for n in m.node_tree.nodes if n.bl_idname=='ShaderNodeMath' and n.operation=='POWER' and abs(n.inputs[1].default_value-1.85)<1e-4),None)
        if w and q['smoke']['edge']:   # the importer feathers CS2's cells outwards; thick smoke would make that rim solid
            T=m.node_tree; to=[l.to_socket for l in w.outputs[0].links]; e=T.nodes.new('ShaderNodeMapRange'); e.interpolation_type='SMOOTHSTEP'; e.label='Smoke edge'; e.location=(w.location.x+60,w.location.y-160); e.inputs[1].default_value,e.inputs[2].default_value=q['smoke']['edge']; T.links.new(w.outputs[0],e.inputs[0]); [T.links.new(e.outputs[0],t) for t in to]
        for n in m.node_tree.nodes:
            if n.bl_idname=='ShaderNodeTexNoise' and q['smoke']['detail'] is not None: n.inputs['Detail'].default_value=q['smoke']['detail']
            if n.bl_idname=='ShaderNodeTexImage' and q['smoke']['shape']['on']: n.interpolation='Linear'   # cell by cell shows as blocks
            d={'Smoke density':'density','Skylight':'sky','Ambient fill':'fill','Edge movement':'drift'}.get(n.label) if n.bl_idname=='ShaderNodeValue' else None
            if d: n.outputs[0].default_value*=q['smoke'][d]*(min(1,max(q['smoke']['indoors'],2*up_)) if d=='sky' else 1)
            if d=='fill' and q['smoke']['room']['on']: n.outputs[0].default_value+=q['smoke']['room']['fill']*max(0,1-2*up_)
            if n.bl_idname=='ShaderNodeMath' and n.operation=='POWER' and abs(n.inputs[1].default_value-2)<1e-4: n.inputs[1].default_value=q['smoke']['top']   # the importer spreads the sky's light over the whole upper half
            if n.bl_idname=='ShaderNodeVolumePrincipled':
                for k in('Color','Emission Color'):
                    if n.inputs[k].is_linked: print('ONE smoke',k,'is driven, left alone'); continue
                    v=n.inputs[k].default_value; old=[round(x,2) for x in v[:3]]; z=q['smoke']; t=z['tint']; base=(list(z['white']) if isinstance(z['white'],(list,tuple)) else [z['white']]*3) if k=='Color' else [z['bright']*w for w in z['color']]; base=[float(b*w) for b,w in zip(base,near[k=='Color'])]; l_=sum(a*b for a,b in zip(base,smoke_shape.LUM)); base=[b*(1-w_)+l_*(1. if k=='Color' else c)*w_ for b,c in zip(base,own)]; n.inputs[k].default_value=(*[min(1,b*(1-t)+x*t) for b,x in zip(base,v)],1); print('ONE smoke',k,old,'->',[round(x,2) for x in n.inputs[k].default_value[:3]])
    P_=next((c for c in (E_.children_recursive if E_ else []) if c.name=='Source 2 particles'),None); done=0
    for m in {x for o in (P_.all_objects if P_ else []) if o.type=='MESH' for x in o.data.materials if x}:   # smoke wisps have the team colour fixed in their shader
        for n in m.node_tree.nodes:
            for i in (n.inputs if n.bl_idname=='ShaderNodeVectorMath' else []):
                if not i.is_linked and i.type=='VECTOR' and max(abs(a-b) for a,b in zip(i.default_value,(.52,.34,.18)))<.005:
                    v=tuple(i.default_value); g=.2126*v[0]+.7152*v[1]+.0722*v[2]; i.default_value=[g*(1-q['smoke']['tint'])*w+x*q['smoke']['tint'] for x,w in zip(v,q['smoke']['color'])]; done+=1
    print('ONE smoke wisps recoloured',done)
    print('ONE colour',main.view_settings.view_transform,main.view_settings.look,main.view_settings.exposure)
    if main.view_settings.view_transform=='AgX': main.view_settings.view_transform='Standard'
    main.cycles.diffuse_bounces=q['light']['bounces']   
    t=main.compositing_node_group; L=[x for x in t.nodes if x.bl_idname=='CompositorNodeRLayers']; fg=next(x for x in L if x.scene!=main); bg=next(x for x in L if x.scene==main)
    nx=bg.outputs['Image'].links[0].to_node; t.links.new((bg if nx.bl_idname=='CompositorNodeAlphaOver' else nx).outputs['Image'],next(x for x in t.nodes if x.bl_idname=='NodeGroupOutput').inputs['Image']); t.nodes.remove(fg)
    B=lambda n:next((len(c.all_objects) for c in (E_.children_recursive if E_ else []) if c.name.startswith(n)),0); d=json.load(open(shot_file)) if shot_file else dict(shots=[],hits=[])
    if q['light']['once'] or q['light']['sun_shine']: import stored_light; stored_light.apply(main,q['light'])
    print('ONE smoke with its own sun',smoke_shape.sun(main,[o for o in (E_.all_objects if E_ else []) if 'mvm_smoke_color' in o],q['smoke']['sun'])); [smoke_shape.room_light(main,o,n_,q['smoke']['room']) for o,n_ in roofed]; print('ONE smoke under a roof',len(roofed))   # after the sun's shine, which goes by what the sun leaves out
    if q['light']['gun_apart']: import gun_bounce; print('LIGHT no bounced light on the gun, materials',gun_bounce.apply())   # for a scene whose map has bounces
    A=arrange(main); print('ONE collections',A)
    return dict(collections=A,scene=main.name,frames=main.frame_end,fps=main.render.fps,shots=len(d['shots']),unpaired=not main.get('shots_paired','').endswith(f" of {len(d['shots'])}") if d['shots'] and extras else False,hits=len(d['hits']),smokes=B('Recorded smoke'),fire=B('Recorded fire'))
def quality(s,q):
    """Render settings on the finished scene."""
    c=s.cycles; r=s.render; r.engine='CYCLES'; c.device='GPU'; c.samples=q['render']['samples']; c.use_light_tree=q['light']['tree']; c.use_denoising=True; c.denoiser='OPENIMAGEDENOISE'; c.denoising_prefilter='FAST'; c.denoising_use_gpu=True; r.resolution_percentage=q['render']['percent']; r.use_persistent_data=True
    r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGB'; r.use_simplify=True; c.texture_limit_render=str(q['render']['textures'] or 'OFF')
def import_recording(take,local,scratch,in_tick,out_tick,options=None,texture_size=1024,tell=None,map_file=None,extras=None,poses=None,ahead=None):
    """`take`: a SourceMVM recording folder, only read. `local` as in finish(), plus sourcemvm (its folder with src/) and map_data_tool. importer_fixes: a folder with a newer blender_take_lightmaps.py and what it imports, used in place of SourceMVM's own.
    `map_file`: another map or a small .blend instead of the recorded map; a .blend gets no map lighting. `poses`: Sightline's camera.csv for the same ticks; with it the frames
    get the ticks they really show (clock.py), and in_tick and out_tick are the demo's own. `ahead`: how far the recording's names are ahead, if Sightline has found it already."""
    import runpy,shutil; q=settings.merge(options); src=os.path.join(str(local['sourcemvm']),'src','Python','blender'); src in sys.path or sys.path.insert(0,src); new=local.get('importer_fixes'); new and (sys.path.insert(0,str(new)),__import__('blender_take_lightmaps')); fixed=os.path.join(str(scratch),'take'); os.makedirs(fixed)
    for n in os.listdir(str(take)):   # all but the folder these copies are in; the importer also wants the recorded picture
        p=os.path.join(str(take),n)
        if n!='work': (shutil.copytree if os.path.isdir(p) else shutil.copy2)(p,os.path.join(fixed,n))
    import clock; clock.settle(fixed); raw=os.path.join(str(scratch),'as-recorded.jsonl'); os.replace(os.path.join(fixed,'scene.jsonl'),raw)
    tell and tell('Steadying the gun and hands'); keep=sys.argv; sys.argv=['fix',raw,os.path.join(fixed,'scene.jsonl')]
    try: runpy.run_path(os.path.join(h,'fix_viewmodel2.py'),run_name='__main__')
    finally: sys.argv=keep; os.remove(raw)
    if ahead is not None: clock.whole(fixed,in_tick,out_tick-1,ahead); clock.rename(fixed,ahead)
    elif poses:
        ahead,deg,units=clock.measure(os.path.join(fixed,'frames.csv'),str(poses)); clock.rename(fixed,ahead); print('CLOCK the recording names its frames %d ticks ahead; the view then differs by %.2f degrees and %.1f units'%(ahead,deg,units))
    import private; check=private.Check(private.blank(fixed),lambda:private.known(fixed,local))   # no name or SteamID ever gets into the scene
    if extras and q['tracer']['others']:   # which way the other players' bullets went, as far as CS2's own picture shows it
        import streaks; tell and tell("Looking for the other players' bullets"); x=json.load(open(extras,encoding='utf-8')); seen=streaks.find(fixed,x['bullets'],work=str(scratch)); extras=os.path.join(str(scratch),'extras.json'); json.dump(x,open(extras,'w',encoding='utf-8')); print('ONE streaks of other players found',seen)
    held=clock.hold(fixed,out_tick-1); held and print('CLOCK the last',held,'frames keep the view from before the death')   # after the streaks: they need the camera each picture was taken with
    shot_file=os.path.join(str(scratch),'shots.json'); shots_of(fixed,in_tick,out_tick,shot_file,extras)
    import blender_take as mvm; said=mvm.export_progress
    if q['smoke']['shape']['on']: import blender_take_smoke,smoke_shape; smoke_shape.install(blender_take_smoke,q['smoke']['shape'])
    if tell: mvm.export_progress=lambda m:(said(m),tell(m))
    try: mvm.main([str(a) for a in('--take',fixed,'--output',os.path.join(str(scratch),'scene.blend'),'--gameinfo',os.path.join(str(local['game']),'gameinfo.gi'),'--vrf',local['source2viewer'],'--cache',local['cache'],'--in-tick',in_tick,'--out-tick',out_tick,'--engine','cycles','--max-texture',texture_size,*(('--map',map_file) if map_file else ()),*(('--full-map',) if str(map_file).endswith('.blend') else ('--map-data-tool',local['map_data_tool'],'--baked-lighting','--keep-map-fragments','--visible-area')))])
    finally: mvm.export_progress=said
    r=finish(q,shot_file,local,extras,os.path.join(fixed,'smoke-journal.json'),tell); private.cut_paths(); left=check.left()
    if left: raise private.StillNamed(', '.join(f'{k} ({n})' for k,n in left.items()))
    v=os.path.join(str(scratch),'scene-volumes'); r['folders']=[v] if os.path.isdir(v) else []; return r
