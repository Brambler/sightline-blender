"""Three things SourceMVM's importer leaves out of CS2's map materials, put back with the formulas of Source 2 Viewer's renderer
(ValveResourceFormat 549c8410, Renderer/Shaders/csgo/csgo_effects.frag.slang, csgo_complex, features/decal_texture_ps.slang):
 tint masks    the tint colours only the masked part of a texture (container trim, sign panels)
 second layer  F_DECAL_TEXTURE: a picture on the second UV map (radiation signs on containers)
 steam cards   csgo_effects: moving masks, edge fade and distance fade, where the importer drew plain white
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
    print('ONE map fixes: tint masks',n['mask'],'second layers',n['decal'],'steam',n['steam'],'textures',len(names),'missing',miss[:5],'skipped',odd[:8]); return n
