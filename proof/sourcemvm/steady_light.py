"""The importer lights the first-person gun and arms from one spot of the map's baked light, found under the player each frame. That
spot jumps, and the gun changes colour in one frame. Here the light's colour is read per frame, smoothed over time and given to the
shader directly. World models sharing the materials keep theirs. Call after any gun swap."""
import bpy,numpy as np
KEY,COL='source_ground_light','source_ground_color'
def fcurves(o):
    a=o.animation_data and o.animation_data.action
    return [(cb,c) for l in a.layers for st in l.strips for cb in st.channelbags for c in cb.fcurves] if a else []
def fix(sigma=9,gain=1.):
    main=next(s for s in bpy.data.scenes if 'mvm_demo_in_tick' in s); N=main.frame_end; O=[o for o in bpy.data.scenes['First-person models'].objects if o.type=='MESH' and KEY in o]; done=set(); img=None
    for o in O:
        for m in o.data.materials:
            for n in (m.node_tree.nodes if m and m.node_tree else []):
                g=getattr(n,'node_tree',None)
                if not g or g.name in done: continue
                at=next((x for x in g.nodes if x.bl_idname=='ShaderNodeAttribute' and x.attribute_name==KEY),None); tx=next((x for x in g.nodes if x.bl_idname=='ShaderNodeTexImage'),None)
                if not at or not tx: continue
                done.add(g.name); img=tx.image; L=g.links; to=tx.outputs['Color'].links[0].to_socket; sp=next(x for x in g.nodes if x.bl_idname=='ShaderNodeSeparateXYZ'); zs=sp.outputs['Z'].links[0].to_socket; L.remove(sp.outputs['Z'].links[0]); zs.default_value=1
                s=g.nodes.new('ShaderNodeVectorMath'); s.operation='SCALE'; L.new(tx.outputs['Color'],s.inputs[0]); L.new(sp.outputs['Z'],s.inputs['Scale']); c=g.nodes.new('ShaderNodeAttribute'); c.attribute_type='OBJECT'; c.attribute_name=COL
                p=g.nodes.new('ShaderNodeVectorMath'); p.operation='ADD'; L.new(s.outputs['Vector'],p.inputs[0]); L.new(c.outputs['Vector'],p.inputs[1]); L.new(p.outputs['Vector'],to)
    if img is None: print('LIGHT nothing to do'); return
    w,h=img.size; P=np.empty(w*h*4,'f4'); img.pixels.foreach_get(P); P=P.reshape(h,w,4)[...,:3]; print('LIGHT image',w,h,img.colorspace_settings.name,'groups',len(done))
    def sample(u,v):
        x=np.clip(u*w-.5,0,w-1.001); y=np.clip(v*h-.5,0,h-1.001); i,j=int(x),int(y); a,b=x-i,y-j; return (P[j,i]*(1-a)+P[j,i+1]*a)*(1-b)+(P[j+1,i]*(1-a)+P[j+1,i+1]*a)*b
    memo={}; t=np.arange(-4*sigma,4*sigma+1); K=np.exp(-t*t/2/sigma**2); K/=K.sum()
    for o in O:
        F=[(cb,c) for cb,c in fcurves(o) if KEY in c.data_path]; now=tuple(o[KEY]); ch={c.array_index:c for _,c in F}; uv=np.array([[ch[i].evaluate(f) if i in ch else now[i] for i in range(3)] for f in range(1,N+1)]); k=uv.tobytes()
        if k not in memo:
            raw=np.array([sample(*x[:2])*x[2] for x in uv]); q=np.pad(raw,((4*sigma,)*2,(0,0)),'edge'); memo[k]=(raw,np.stack([np.convolve(q[:,i],K,'valid') for i in range(3)],1))
            st=lambda a:np.abs(np.diff(a,axis=0)).max()/max(a.mean(),1e-6); print('LIGHT biggest step, share of the mean: %.3f -> %.3f'%(st(raw),st(memo[k][1])),'mean',raw.mean(0).round(3))
        for cb,c in F: cb.fcurves.remove(c)
        o[KEY]=(0.,0.,0.)
        for f,v in enumerate(memo[k][1],1): o[COL]=tuple(float(x)*gain for x in v); o.keyframe_insert(f'["{COL}"]',frame=f)
def shade(vis,sigma=4,bounce=.45):
    """The gun's own scene has no map in it, so indoors nothing stops the sun or the sky's reflections. Follow what skyvis.py traced
    per frame; where the sky is hidden, shiny parts reflect the colour of the light under the player instead."""
    q=np.load(vis); t=np.arange(-4*sigma,4*sigma+1); K=np.exp(-t*t/2/sigma**2); K/=K.sum(); sm=lambda x:np.convolve(np.pad(x,4*sigma,'edge'),K,'valid'); sun,sky=sm(q['sun']),sm(q['sky'])
    s=bpy.data.scenes['First-person models']; sky=np.minimum(sky/.9,1)
    for o in s.objects:
        if o.type=='LIGHT' and o.data.type=='SUN':
            if o.name.startswith('light_environment'):
                o.data=o.data.copy(); e=o.data.energy
                for f,v in enumerate(sun,1): o.data.energy=e*float(v); o.data.keyframe_insert('energy',frame=f)
    w=s.world=s.world.copy(); n=w.node_tree; out=next(x for x in n.nodes if x.bl_idname=='ShaderNodeOutputWorld' and x.is_active_output); old=out.inputs['Surface'].links[0].from_socket; mix=n.nodes.new('ShaderNodeMixShader'); bg=n.nodes.new('ShaderNodeBackground'); lp=n.nodes.new('ShaderNodeLightPath')
    n.links.new(lp.outputs['Is Glossy Ray'],bg.inputs['Strength']); n.links.new(bg.outputs[0],mix.inputs[1]); n.links.new(old,mix.inputs[2]); n.links.new(mix.outputs[0],out.inputs['Surface'])
    g=next(o for o in s.objects if o.type=='MESH' and COL in o)
    C=[c for _,c in fcurves(g) if COL in c.data_path]; col={c.array_index:c for c in C}
    for f,v in enumerate(sky,1):
        mix.inputs[0].default_value=float(v); mix.inputs[0].keyframe_insert('default_value',frame=f); bg.inputs[0].default_value=(*[bounce*col[i].evaluate(f) for i in range(3)],1); bg.inputs[0].keyframe_insert('default_value',frame=f)
    print('LIGHT sun %.2f-%.2f sky %.2f-%.2f'%(sun.min(),sun.max(),sky.min(),sky.max()))
EACH=[]   # to call before each frame is rendered
def surround(folder,vis,sigma=5,sky_max=12.):
    """Light the gun with the small pictures pano.py took around it, instead of one spot of the floor. The imported map is cut to
    what the player sees, so where a picture looks through a missing wall (skyvis.py knows) it takes the room's average colour."""
    import glob,os
    s=bpy.data.scenes['First-person models']; main=next(x for x in bpy.data.scenes if 'mvm_demo_in_tick' in x); N=main.frame_end; q=np.load(vis); shade(vis)
    def read(p):
        i=bpy.data.images.load(p); w,h=i.size; b=np.empty(w*h*4,'f4'); i.pixels.foreach_get(b); bpy.data.images.remove(i); return b.reshape(h,w,4)   # row 0 at the bottom
    F=sorted(p for p in glob.glob(folder+'/*.exr') if os.path.basename(p)[:4].isdigit()); at=np.array([int(os.path.basename(p)[:4]) for p in F]); P=np.array([read(p) for p in F]); sky=np.minimum(read(folder+'/sky.exr')[...,:3],sky_max); H,W=sky.shape[:2]
    area=np.cos((np.arange(H)+.5)/H*np.pi-np.pi/2)[:,None]*np.ones((1,W)); E=[]
    for f,p in zip(at,P):
        a=p[...,3:].clip(0,1); k=np.abs(q['grid_frames']-f).argmin(); shut=np.kron(q['grid'][k][::-1],np.ones((H//16,W//32)))[...,None]; m=area[...,None]*a; fill=(p[...,:3]*area[...,None]).sum((0,1))/m.sum(); E.append(p[...,:3]+(1-a)*(shut*fill+(1-shut)*sky))
    E=np.minimum(np.array(E),60.); t=np.arange(1,N+1); j=np.clip(np.searchsorted(at,t,'right')-1,0,len(at)-2); x=((t-at[j])/(at[j+1]-at[j])).clip(0,1)[:,None,None,None]; A=E[j]*(1-x)+E[j+1]*x
    g=np.arange(-3*sigma,3*sigma+1); K=np.exp(-g*g/2/sigma**2); K/=K.sum(); B=np.pad(A,((3*sigma,)*2,(0,0),(0,0),(0,0)),'edge'); A=sum(w*B[i:i+N] for i,w in enumerate(K))
    for o in s.objects:
        if o.type=='MESH' and COL in o:
            for cb,c in fcurves(o):
                if COL in c.data_path: cb.fcurves.remove(c)
            o[COL]=(0.,0.,0.)
    w=s.world=bpy.data.worlds.new('around the gun'); w.use_nodes=True; n=w.node_tree; n.nodes.clear(); e=n.nodes.new('ShaderNodeTexEnvironment'); b=n.nodes.new('ShaderNodeBackground'); o=n.nodes.new('ShaderNodeOutputWorld'); n.links.new(e.outputs[0],b.inputs[0]); n.links.new(b.outputs[0],o.inputs[0]); last=[None]
    def each(f):
        i=bpy.data.images.new(f'around {f}',W,H,alpha=False,float_buffer=True); i.colorspace_settings.name='Linear Rec.709'; i.pixels.foreach_set(np.dstack([A[f-1],np.ones((H,W))]).astype('f4').ravel()); i.update(); i.pack(); e.image=i
        if last[0]: bpy.data.images.remove(last[0])
        last[0]=i
    EACH.append(each); m=(A*area[None,...,None]).sum((1,2))/area.sum(); print('LIGHT around',len(F),'pictures, mean colour first/last',m[0].round(3),m[-1].round(3),'biggest step %.3f'%(np.abs(np.diff(m,axis=0)).max()/m.mean()))
