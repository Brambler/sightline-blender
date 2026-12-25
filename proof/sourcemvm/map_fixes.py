"""Seven things SourceMVM's importer leaves out of CS2's map materials, put back with the formulas of Source 2 Viewer's renderer
(ValveResourceFormat 549c8410, Renderer/Shaders/csgo/csgo_effects.frag.slang, csgo_complex, features/decal_texture_ps.slang):
 tint masks    the tint colours only the masked part of a texture (container trim, sign panels)
 second layer  F_DECAL_TEXTURE: a picture on the second UV map (radiation signs on containers)
 steam cards   csgo_effects: moving masks, edge fade and distance fade, where the importer drew plain white
 metal         a surface CS2 calls metal by one number (g_flMetalness) instead of a picture; the map converter writes no metal for those
 overlay tint  a tinted overlay that darkens what lies below (F_BLEND_MODE 3): twice its tint, as it is. The importer takes the tint through the gamma curve first,
               so Nuke's floor arrows took 7 % of the light away where CS2 takes about 65 %
 no tint       F_NOTINT: a part of a coloured prop that keeps its own colour. The importer painted it too, so the concrete foot of Nuke's yellow posts came out brown
 self lit      a surface that glows somewhere (lamps, windows, vending machines) got no stored light at all, so whatever does not glow on it was black: the end caps of Nuke's tube lamps
Left out: depth feather (steam fading where it meets a wall) and fog on steam. Textures come from the installed game into `folder`, kept local."""
import bpy,os,subprocess
U=.0254
def vm(m):
    v=m.get('vmat'); return v.to_dict() if v is not None and hasattr(v,'to_dict') else None
def wanted(q):
    W=[]
    for m in bpy.data.materials:
        v=vm(m)
        if not v or not m.node_tree: continue
        s=v.get('ShaderName'); i=v.get('IntParams',{}); t=v.get('TextureParams',{}); W.append((m,s,i,v.get('FloatParams',{}),v.get('VectorParams',{}),t,dict(mask=q['tint_masks'] and s=='csgo_complex.vfx' and i.get('F_TINT_MASK') and t.get('g_tTintMask'),decal=q['second_layer'] and s=='csgo_complex.vfx' and i.get('F_DECAL_TEXTURE') and t.get('g_tDecal'),steam=q['steam'] and s=='csgo_effects.vfx')))
    return [w for w in W if any(w[6].values())]
def fetch(names,folder,cli,pak,maps=()):
    miss=[n for n in names if not os.path.exists(os.path.join(folder,n[:-5]+'.png'))]
    for src in (pak,*maps):
        for k in range(0,len(miss),30):
            subprocess.run([cli,'-i',src,'-o',folder,'-d','-f',','.join(x+'_c' for x in miss[k:k+30])],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=600)
        miss=[n for n in miss if not os.path.exists(os.path.join(folder,n[:-5]+'.png'))]
        if not miss: break
    return miss
def image(folder,name,srgb):
    p=os.path.join(folder,name[:-5]+'.png')
    if not os.path.exists(p): return None
    i=bpy.data.images.load(p,check_existing=True); i.colorspace_settings.name='sRGB' if srgb else 'Non-Color'; i.alpha_mode='CHANNEL_PACKED'; return i
def metal():
    """Metal surfaces whose metalness is one number. Their share of the stored light goes down by itself: its group has the same input."""
    n=[]
    for m in bpy.data.materials:
        v=vm(m)
        if not v or not m.node_tree or v.get('ShaderName') not in('csgo_complex.vfx','csgo_lightmappedgeneric.vfx') or v.get('IntParams',{}).get('F_METALNESS_TEXTURE'): continue
        k=float(v.get('FloatParams',{}).get('g_flMetalness',0))
        if k<=0: continue
        for x in m.node_tree.nodes:
            i=x.inputs.get('Metallic')
            if i is None: continue
            for l in list(i.links): m.node_tree.links.remove(l)
            i.default_value=min(1.,k)
        n.append(m.name)
    return n
def overlay_tint():
    n=[]
    for m in bpy.data.materials:
        if m.get('mvm_overlay_blend')!=3 or (vm(m) or {}).get('ShaderName')!='csgo_static_overlay.vfx' or not m.node_tree or 'overlay_tint' in m: continue
        t=m.node_tree; cf=next((x for x in t.nodes if x.bl_idname=='ShaderNodeMix' and x.label=='Color Factor'),None)
        if not cf: continue
        A,B=(next(i for i in cf.inputs if i.type=='RGBA' and i.name==k) for k in 'AB'); R=next(o for o in cf.outputs if o.type=='RGBA'); sep=next((l.to_node for l in R.links if l.to_node.bl_idname=='ShaderNodeSeparateXYZ'),None); com=next((x for x in t.nodes if x.bl_idname=='ShaderNodeCombineXYZ' and x.outputs[0].is_linked),None)
        if B.is_linked or not A.is_linked or not sep or not com: continue
        t.links.new(A.links[0].from_socket,sep.inputs[0]); to=[l.to_socket for l in com.outputs[0].links]; v=t.nodes.new('ShaderNodeVectorMath'); v.operation='MULTIPLY'; v.label='Overlay tint'; v.inputs[1].default_value=tuple(B.default_value)[:3]; t.links.new(com.outputs[0],v.inputs[0]); [t.links.new(v.outputs[0],x) for x in to]; m['overlay_tint']=True; n.append(m.name)
    return n
def no_tint():
    n=[]
    for m in bpy.data.materials:
        v=vm(m)
        if not v or not m.node_tree or not v.get('IntParams',{}).get('F_NOTINT'): continue
        cf=next((x for x in m.node_tree.nodes if x.bl_idname=='ShaderNodeMix' and x.label=='Color Factor'),None); b=cf and next(i for i in cf.inputs if i.type=='RGBA' and i.name=='B')
        if not cf or b.is_linked: continue
        b.default_value=(1,1,1,1); n.append(m.name)
    return n
def self_lit():
    """Adds the stored light to the glow, from the same place as the part's neighbours: the light probes for a prop, the light map for a wall. Before stored_light.py."""
    from blender_take_lightmaps import FACE_MASK,sync_irradiance_inputs
    G=lambda k:next((g for g in bpy.data.node_groups if g.name.startswith(k) and not g.library),None); probe,wall=G('Source probe irradiance'),G('Source baked irradiance'); at={}; n=[]
    for o in bpy.data.objects:
        if o.type!='MESH': continue
        k=probe if 'source_probe_px' in o else wall if FACE_MASK in o.data.attributes else None
        if k:
            for s in o.material_slots:
                if s.material: at.setdefault(s.material.name,[]).append(k)
    for m in list(bpy.data.materials):
        if m.name not in at or not m.node_tree or m.library or any(x.bl_idname=='ShaderNodeGroup' and x.node_tree and 'irradiance' in x.node_tree.name for x in m.node_tree.nodes): continue
        t=m.node_tree; p=next((x for x in t.nodes if x.bl_idname=='ShaderNodeBsdfPrincipled'),None); e=p and p.inputs['Emission Color']; f=p and p.inputs['Emission Strength']
        if not p or not e.is_linked or f.is_linked: continue
        g=t.nodes.new('ShaderNodeGroup'); g.node_tree=max(set(at[m.name]),key=at[m.name].count); sync_irradiance_inputs(t,p,g)
        a=t.nodes.new('ShaderNodeVectorMath'); a.operation='SCALE'; a.inputs['Scale'].default_value=f.default_value; t.links.new(e.links[0].from_socket,a.inputs[0]); b=t.nodes.new('ShaderNodeVectorMath'); b.operation='ADD'; b.label='Glow and stored light'; t.links.new(a.outputs[0],b.inputs[0]); t.links.new(g.outputs['Irradiance'],b.inputs[1]); t.links.new(b.outputs[0],e); f.default_value=1.; n.append(m.name)
    return n
def apply(q,folder,cli,pak,maps=()):
    W=wanted(q); names=sorted({t for w in W for t in [w[6]['mask'],w[6]['decal'],*([w[5].get(f'g_tMask{k}') for k in(1,2,3)] if w[6]['steam'] else [])] if t}); os.makedirs(folder,exist_ok=True); miss=fetch(names,folder,cli,pak,maps); n=dict(mask=0,decal=0,steam=0); odd=[]
    for m,s,I,F,V,T,do in W:
        t=m.node_tree; N=t.nodes; L=t.links; cf=next((x for x in N if x.bl_idname=='ShaderNodeMix' and x.label=='Color Factor'),None); base=next((x for x in N if x.bl_idname=='ShaderNodeTexImage' and x.label=='BASE COLOR'),None)
        if not base: odd.append(m.name); continue
        def tex(name,srgb,second=False):
            i=image(folder,name,srgb)
            if not i: return None
            x=N.new('ShaderNodeTexImage'); x.image=i; x.extension=base.extension
            if second: u=N.new('ShaderNodeUVMap'); u.uv_map='UVMap.001'; L.new(u.outputs[0],x.inputs[0])
            elif base.inputs[0].is_linked: L.new(base.inputs[0].links[0].from_socket,x.inputs[0])
            return x
        rgba=lambda n,k:[x for x in (n.inputs if k!='Result' else n.outputs) if x.type=='RGBA' and x.name==k][0]
        def mix(a,b,f):
            x=N.new('ShaderNodeMix'); x.data_type='RGBA'; x.blend_type='MIX'; fi=next(y for y in x.inputs if y.name=='Factor' and y.type=='VALUE')
            for sock,v in((rgba(x,'A'),a),(rgba(x,'B'),b),(fi,f)):
                if hasattr(v,'is_output'): L.new(v,sock)
                else: sock.default_value=v
            return rgba(x,'Result')
        if do['mask']:
            x=cf and tex(do['mask'],False,bool(I.get('g_bUseSecondaryUvForTintMask')))
            if x and not rgba(cf,'B').is_linked: sp=N.new('ShaderNodeSeparateColor'); L.new(x.outputs[0],sp.inputs[0]); L.new(mix((1,1,1,1),tuple(rgba(cf,'B').default_value),sp.outputs[0]),rgba(cf,'B')); n['mask']+=1
            elif not cf: odd.append(m.name+' (no tint)')
        if do['decal']:
            x=tex(do['decal'],True,bool(I.get('g_bUseSecondaryUvForDecal',1))); out=rgba(cf,'Result') if cf else base.outputs[0]
            if x:
                to=[l.to_socket for l in out.links]; r=mix(out,x.outputs[0],x.outputs[1])
                if I.get('F_DECAL_BLEND_MODE'): k=r.node; k.blend_type='MULTIPLY'; [L.remove(l) for y in k.inputs if y.name=='Factor' for l in list(y.links)]; next(y for y in k.inputs if y.name=='Factor' and y.type=='VALUE').default_value=1
                for z in to: L.new(r,z)
                n['decal']+=1
        if do['steam']:
            M=lambda op,*a:(lambda x:([L.new(v,x.inputs[i]) if hasattr(v,'is_output') else setattr(x.inputs[i],'default_value',v) for i,v in enumerate(a)],x.outputs[0])[1])((lambda x:(setattr(x,'operation',op),x)[1])(N.new('ShaderNodeMath')))
            sat=lambda v:M('MINIMUM',M('MAXIMUM',v,0.),1.); f=lambda k,d:float(F.get(k,d)); uv=N.new('ShaderNodeUVMap'); uv.uv_map='UVMap'; tm=N.new('ShaderNodeValue'); d=tm.outputs[0].driver_add('default_value').driver; d.type='SCRIPTED'; sc=bpy.context.scene; d.expression=f'frame/{sc.render.fps/sc.render.fps_base:g}'
            va=next((x for x in N if x.bl_idname=='ShaderNodeMath' and x.label=='Mix Vertex Alpha'),None); op=M('MULTIPLY',va.outputs[0] if va else 1.,f('g_flOpacityScale',1))
            for k in(1,2,3):
                i=T.get(f'g_tMask{k}') and image(folder,T[f'g_tMask{k}'],False)
                if not i: continue
                sc_=V.get(f'g_vMask{k}Scale',[1,1]); pan=V.get(f'g_vMask{k}PanSpeed',[0,0]); a=N.new('ShaderNodeVectorMath'); a.operation='MULTIPLY'; L.new(uv.outputs[0],a.inputs[0]); a.inputs[1].default_value=(sc_[0],sc_[1],0); b=N.new('ShaderNodeCombineXYZ'); L.new(M('MULTIPLY',tm.outputs[0],float(pan[0])),b.inputs[0]); L.new(M('MULTIPLY',tm.outputs[0],-float(pan[1])),b.inputs[1])   # Blender's V runs up, the game's down
                c=N.new('ShaderNodeVectorMath'); c.operation='ADD'; L.new(a.outputs[0],c.inputs[0]); L.new(b.outputs[0],c.inputs[1]); x=N.new('ShaderNodeTexImage'); x.image=i; L.new(c.outputs[0],x.inputs[0]); sp=N.new('ShaderNodeSeparateColor'); L.new(x.outputs[0],sp.inputs[0]); op=M('MULTIPLY',op,sp.outputs[0])
            g=N.new('ShaderNodeNewGeometry'); dt=N.new('ShaderNodeVectorMath'); dt.operation='DOT_PRODUCT'; L.new(g.outputs['Incoming'],dt.inputs[0]); L.new(g.outputs['Normal'],dt.inputs[1]); fr=sat(M('MULTIPLY',M('POWER',sat(dt.outputs['Value']),f('g_flFresnelExponent',.001)),f('g_flFresnelFalloff',1))); lo,hi=f('g_flFresnelMin',0),f('g_flFresnelMax',1); op=M('MULTIPLY',op,M('MULTIPLY_ADD',fr,hi-lo,lo))
            if f('g_flFadeDistance',1)>0: cam=N.new('ShaderNodeCameraData'); lo,hi=f('g_flFadeMin',0),f('g_flFadeMax',1); op=M('MULTIPLY',op,M('POWER',M('MULTIPLY_ADD',sat(M('DIVIDE',cam.outputs['View Distance'],f('g_flFadeDistance',1)*U)),hi-lo,lo),f('g_flFadeFalloff',1)))
            if not I.get('F_RENDER_BACKFACES'): op=M('MULTIPLY',op,M('SUBTRACT',1.,g.outputs['Backfacing']))
            e=N.new('ShaderNodeEmission'); L.new(rgba(cf,'Result') if cf else base.outputs[0],e.inputs[0]); tr=N.new('ShaderNodeBsdfTransparent'); out=next(x for x in N if x.bl_idname=='ShaderNodeOutputMaterial' and x.is_active_output); boost=f('g_flColorBoost',1)
            if I.get('F_ADDITIVE_BLEND'): L.new(M('MULTIPLY',op,boost),e.inputs[1]); x=N.new('ShaderNodeAddShader'); L.new(tr.outputs[0],x.inputs[0]); L.new(e.outputs[0],x.inputs[1])
            else: e.inputs[1].default_value=boost; x=N.new('ShaderNodeMixShader'); L.new(op,x.inputs[0]); L.new(tr.outputs[0],x.inputs[1]); L.new(e.outputs[0],x.inputs[2])
            L.new(x.outputs[0],out.inputs['Surface']); m.cycles.emission_sampling='NONE'; n['steam']+=1
            for o in bpy.data.objects:
                if o.type=='MESH' and any(k.material==m for k in o.material_slots): o.visible_shadow=False
    print('ONE map fixes: metal by number',len(metal()) if q['metal'] else 'off','overlay tints',overlay_tint() if q['overlay_tint'] else 'off','untinted again',no_tint() if q['no_tint'] else 'off','self-lit parts given stored light',len(self_lit()) if q['self_lit'] else 'off','| tint masks',n['mask'],'second layers',n['decal'],'steam',n['steam'],'textures',len(names),'missing',miss[:5],'skipped',odd[:8]); return n
