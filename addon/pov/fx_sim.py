"""Plays the small parts of CS2's own particle files that bullet impacts, blood and blasts are made of: bursts of sparks, dots, puffs and chips.
Reads the numbers from the local game's files. Everything here is in Source units and seconds; no Blender in it but the reader."""
import math,random
LIFE,RADIUS,ROLL,COLOR,ALPHA,SEQ,TRAIL,FRAME=1,3,4,6,7,9,10,38
def lerp(a,b,t): return a+(b-a)*t
def bias(t,b): b=min(max(b,.001),.999); return t/((1/b-2)*(1-t)+1)
def num(v,R=None,x=0.,p=None,i=0):
    """A number setting: fixed, random, or following the particle's or effect's age (x)."""
    if v is None: return 0.
    if isinstance(v,(int,float)): return float(v)
    k=v.get('m_nType','').replace('PF_TYPE_','')
    if k in('RANDOM_UNIFORM','RANDOM_BIASED') and R:
        t=R.random(); b=v.get('m_flBiasParameter',0)
        if k=='RANDOM_BIASED' and b: t=bias(t,.5+b/2)
        return lerp(v.get('m_flRandomMin',0),v.get('m_flRandomMax',1),t)
    if k=='PARTICLE_DETAIL_LEVEL': return float(v.get('m_flLOD3',v.get('m_flLiteralValue',1)))
    if k in('PARTICLE_AGE','PARTICLE_AGE_NORMALIZED','COLLECTION_AGE') or p is not None and k in('PARTICLE_NUMBER','PARTICLE_FLOAT'):
        if k=='PARTICLE_NUMBER': x=i
        elif k=='PARTICLE_FLOAT': x=p.get(v.get('m_nScalarAttribute',3),0.)
        S=(v.get('m_Curve') or {}).get('m_spline') or []
        if S and v.get('m_nMapType')=='PF_MAP_TYPE_CURVE':
            if x<=S[0]['x']: return S[0]['y']
            for a,b in zip(S,S[1:]):
                if x<=b['x']: return lerp(a['y'],b['y'],(x-a['x'])/max(b['x']-a['x'],1e-6))
            return S[-1]['y']
        a,b=v.get('m_flInput0',0),v.get('m_flInput1',1); return lerp(v.get('m_flOutput0',0),v.get('m_flOutput1',1),min(max((x-a)/((b-a) or 1),0),1))
    return float(v.get('m_flLiteralValue',0))
def texture(R_):
    """The picture a renderer draws, or None."""
    return next((t.get('m_hTexture') for t in (R_.get('m_vecTexturesInput') or []) if t.get('m_hTexture') and not t.get('m_nTextureType') and t.get('m_bEnabled',True)),None)
def wisps(R_,age,rnd,scale=1.,shift=0.):
    """The second picture that eats holes into smoke as the effect gets older, for a renderer: (picture, True when it's taken away and False when it's multiplied,
    how much, scale, turn, offsets) or None. scale, shift: the particle's two numbers for the shader."""
    t=next((t for t in R_.get('m_vecTexturesInput') or [] if 'breakup' in (t.get('m_hTexture') or '') and t.get('m_bEnabled',True) and t.get('m_nTextureBlendMode','SPRITECARD_TEXTURE_BLEND_MULTIPLY') in('SPRITECARD_TEXTURE_BLEND_MULTIPLY','SPRITECARD_TEXTURE_BLEND_SUBTRACT')),None)
    if not t: return None
    v=t.get('m_flTextureBlend',1.); much=num(v,None,age)
    if isinstance(v,dict) and v.get('m_nMapType')=='PF_MAP_TYPE_REMAP_BIASED' and v.get('m_nType')=='PF_TYPE_COLLECTION_AGE':
        a,b,c,d=v.get('m_flInput0',0),v.get('m_flInput1',1),v.get('m_flOutput0',0),v.get('m_flOutput1',1); much=lerp(c,d,bias(min(max((age-a)/((b-a) or 1),0),1),.5+v.get('m_flBiasParameter',0)/2))
    k=t.get('m_TextureControls') or {}; per=lambda n,x: x if 'EXTRA_DATA' in k.get(n,'') else 1.; own=lambda n:(rnd*n)%1 if k.get('m_bRandomizeOffsets') else 0.
    return t['m_hTexture'],'SUBTRACT' in t.get('m_nTextureBlendMode',''),much,per('m_nPerParticleScale',scale),math.radians(num(k.get('m_flFinalTextureUVRotation',0))*per('m_nPerParticleRotation',scale)),(num(k.get('m_flFinalTextureOffsetU',0))*per('m_nPerParticleOffsetU',shift)+own(7919),num(k.get('m_flFinalTextureOffsetV',0))*per('m_nPerParticleOffsetV',shift)+own(104729))
def control(v,R,first):
    """A number that may hang on CS2's first-person control (control point 3)."""
    if first is not None and isinstance(v,dict) and 'CONTROL_POINT' in v.get('m_nType','') and v.get('m_nControlPoint')==3:
        return num(dict(v,m_nType='PF_TYPE_PARTICLE_AGE'),R,first)
    return num(v,R)
def vec(v,R,d=(0,0,0)):
    if v is None: return list(d)
    if isinstance(v,list): return [float(x or 0) for x in v[:3]]
    if 'FLOAT_COMPONENTS' in v.get('m_nType',''): return [num(v.get('m_FloatComponent'+c),R) for c in 'XYZ']
    return [float(x or 0) for x in (v.get('m_vLiteralValue') or d)[:3]]
def tint(v,R):
    """Colour setting to 0..1 (as stored, sRGB)."""
    if v is None: return (1,1,1)
    if isinstance(v,list): return tuple(x/255 for x in v[:3])
    k=v.get('m_nType','')
    if 'GRADIENT' in k:
        S=(v.get('m_Gradient') or {}).get('m_Stops') or []; t=num(v.get('m_FloatInterp'),R)
        if not S: return (1,1,1)
        for a,b in zip(S,S[1:]):
            if t<=b['m_flPosition']: u=min(max((t-a['m_flPosition'])/max(b['m_flPosition']-a['m_flPosition'],1e-6),0),1); return tuple(lerp(p,q,u)/255 for p,q in zip(a['m_Color'][:3],b['m_Color'][:3]))
        return tuple(x/255 for x in S[-1]['m_Color'][:3])
    return tuple(x/255 for x in v['m_LiteralColor'][:3]) if 'COLOR' in k and v.get('m_LiteralColor') else (1,1,1)
def on(d,part): return [o for o in d.get('m_'+part,[]) if not o.get('m_bDisableOperator') and not o.get('m_bDisabled')]
def axes(n):
    t=(1,0,0) if abs(n[2])>.9 else (0,0,1); x=cross(t,n); l=math.sqrt(dot(x,x)); x=[a/l for a in x]; return x,cross(n,x),list(n)
def along(d):
    """Directions with x along d and z up, as CS2 turns a blood hit."""
    y=cross((0,0,1),d); l=math.sqrt(dot(y,y)); y=[a/l for a in y] if l>1e-4 else [0,1,0]; return list(d),y,cross(d,y)
def cross(a,b): return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def out(A,v): return [A[0][i]*v[0]+A[1][i]*v[1]+A[2][i]*v[2] for i in range(3)]
def ramps(R,age):
    """The colour ramps of a layer at this age, mixed into one, and how much of the picture's own colour they replace."""
    S=[]; own=1.
    for t in R.get('m_vecTexturesInput') or []:
        if 'COLOR_LOOKUP' in t.get('m_nTextureType','') and (t.get('m_Gradient') or {}).get('m_Stops'):
            b=round(num(t.get('m_flTextureBlend',1),None,age)*8)/8; own*=1-b; S=[(g,w*(1-b)) for g,w in S]+[([(q['m_flPosition'],tuple(z/255 for z in q['m_Color'][:3])) for q in t['m_Gradient']['m_Stops']],b)]
    def at(g,x):
        if x<=g[0][0]: return g[0][1]
        for a,b in zip(g,g[1:]):
            if x<=b[0]: u=(x-a[0])/max(b[0]-a[0],1e-6); return tuple(lerp(p,q,u) for p,q in zip(a[1],b[1]))
        return g[-1][1]
    S=[z for z in S if z[1]>0]; k=sum(w for _,w in S) or 1
    return [(x,tuple(round(sum(at(g,x)[i]*w for g,w in S)/k,4) for i in range(3))) for x in sorted({round(q[0],4) for g,_ in S for q in g})] or None,1-own
class Burst:
    keep=0.   # how many of its own radii a particle stays off the ground
    full=False   # True: also the picture's own light on see-through layers that cover, half-mixed colour ramps and the colour taken out
    wisps=False   # True: the second picture that eats holes into smoke, see wisps()
    """One file's particles thrown at `at`. `n`: away from the surface; `away`: where the bullet would glance off to."""
    def __init__(s,doc,at,n,away,R,A=None,fades=False,first=None):
        s.fades,s.first,s.clock=fades,first,0.   # first: how far CS2 has turned its first-person control (0 to 1); None leaves such settings alone
        s.doc,s.at,s.n,s.parts=doc,at,n,[]; A=A or {0:axes(n),1:axes(away)}   # A: the file's control points as (x,y,z) directions
        I=on(doc,'Initializers'); s.ops=on(doc,'Operators'); s.rend=on(doc,'Renderers')
        count=sum(num(e.get('m_nParticlesToEmit',100),R)*(num(e['m_flOpStrength'],R) if 'm_flOpStrength' in e else 1) for e in on(doc,'Emitters') if e['_class']=='C_OP_InstantaneousEmitter')
        cp=lambda o:A.get((o.get('m_TransformInput') or {}).get('m_nControlPoint',o.get('m_nControlPointNumber',0)),A[0])
        late=[num(e.get('m_flStartTime',0),R) for e in on(doc,'Emitters') if e['_class']=='C_OP_InstantaneousEmitter' for _ in range(int(round(num(e.get('m_nParticlesToEmit',100),R))))] if fades else []; same={}; total=min(int(round(count)),doc.get('m_nMaxParticles',1000))
        for num_ in range(total):
            c=doc.get('m_ConstantColor'); p={'x':list(at),'v':[0,0,0],LIFE:num(doc.get('m_flConstantLifespan',1)),RADIUS:num(doc.get('m_flConstantRadius',5)),ROLL:0.,ALPHA:(c[3]/255 if c and len(c)>3 and c[3] is not None else 1.),COLOR:tuple(x/255 for x in c[:3]) if c else (1,1,1),SEQ:doc.get('m_nConstantSequenceNumber',0),TRAIL:.1,FRAME:0.}
            for o in I:
                k=o['_class'][7:]
                if k=='CreateWithinSphereTransform':
                    d=[R.gauss(0,1) for _ in 'xyz']; b=vec(o.get('m_vecDistanceBias'),R,(1,1,1)); d=[x*y for x,y in zip(d,b)]; ab=vec(o.get('m_vecDistanceBiasAbs'),R); d=[abs(x) if q else x for x,q in zip(d,ab)]; l=math.sqrt(dot(d,d)) or 1; d=out(cp(o),[x/l for x in d]); r=lerp(num(o.get('m_fRadiusMin'),R),num(o.get('m_fRadiusMax'),R),R.random()); sp=lerp(num(o.get('m_fSpeedMin'),R),num(o.get('m_fSpeedMax'),R),R.random())
                    box=out(cp(o),[R.uniform(a,b) for a,b in zip(vec(o.get('m_LocalCoordinateSystemSpeedMin'),R),vec(o.get('m_LocalCoordinateSystemSpeedMax'),R))]); p['x']=[a+r*b for a,b in zip(p['x'],d)]; p['v']=[a+sp*b+c for a,b,c in zip(p['v'],d,box)]
                elif k in('VelocityRandom','InitialVelocityNoise'):
                    lo,hi=(('m_LocalCoordinateSystemSpeedMin','m_LocalCoordinateSystemSpeedMax') if k=='VelocityRandom' else ('m_vecOutputMin','m_vecOutputMax')); p['v']=[a+b for a,b in zip(p['v'],out(cp(o),[R.uniform(a,b) for a,b in zip(vec(o.get(lo),R),vec(o.get(hi),R))]))]
                elif k=='InitFloat':
                    f=o.get('m_nOutputField',3); q=o.get('m_InputValue') or {}
                    if 'CONTROL_POINT' in str(q.get('m_nType') if isinstance(q,dict) else ''):
                        if first is not None and q.get('m_nControlPoint')==3 and 'SCALE' in o.get('m_nSetMethod',''): p[f]=p.get(f,1.)*control(q,R,first)
                        continue   # scaled by distance to the viewer: left at full
                    x=num(q,R,0.,p,num_); p[f]=p.get(f,1.)*x if 'SCALE' in o.get('m_nSetMethod','') else x
                elif k=='InitFloatCollection': f=o.get('m_nOutputField',3); p[f]=same.setdefault(id(o),num(o.get('m_InputValue'),R))   # one draw for the whole burst
                elif k=='RemapScalarToVector' and o.get('m_nFieldOutput',0)==0:
                    a,b=o.get('m_flInputMin',0),o.get('m_flInputMax',1); t=min(max((p.get(o.get('m_nFieldInput',3),0.)-a)/((b-a) or 1),0),1); p['x']=[u+w for u,w in zip(at,out(A[0],[lerp(u,w,t) for u,w in zip(vec(o.get('m_vecOutputMin'),R,(0,0,0)),vec(o.get('m_vecOutputMax'),R,(1,1,1)))]))]
                elif k=='RingWave':   # evenly round the axis, thrown along the spoke
                    n_=num(o.get('m_flParticlesPerOrbit',-1),R) if 'orbit' not in same else same['orbit']; same['orbit']=n_; same.setdefault('turn',R.random()*math.tau); w=same['turn']+math.tau*num_/(n_ if n_>0 else total) if o.get('m_bEvenDistribution') else R.random()*math.tau; t=math.radians(num(o.get('m_flPitch',0),R)); e=(math.cos(w),math.sin(w),0.); e=(e[0]*math.cos(t)+e[2]*math.sin(t),e[1],-e[0]*math.sin(t)+e[2]*math.cos(t)); e=out(A[0],e); q=num(o.get('m_flInitialRadius',0),R); v=lerp(num(o.get('m_flInitialSpeedMin',0),R),num(o.get('m_flInitialSpeedMax',0),R),R.random()); p['x']=[a+q*b for a,b in zip(p['x'],e)]; p['v']=[a+v*b for a,b in zip(p['v'],e)]
                elif k=='AgeNoise': p['born']=R.uniform(o.get('m_flAgeMin',0),o.get('m_flAgeMax',0))   # starts this share of its life old
                elif k=='RandomColor' and ('m_ColorMin' in o or 'm_ColorMax' in o): t=R.random(); a,b=[[(x if x is not None else 255)/255 for x in (o.get(m) or [255]*3)[:3]] for m in('m_ColorMin','m_ColorMax')]; p[COLOR]=tuple(lerp(x,y,t) for x,y in zip(a,b))
                elif k=='RandomSequence': p[SEQ]=R.randint(*sorted((o.get('m_nSequenceMin',0),o.get('m_nSequenceMax',0))))
                elif k=='PositionOffset': q=[R.uniform(*sorted(x)) for x in zip(vec(o.get('m_OffsetMin'),R),vec(o.get('m_OffsetMax'),R))]; q=[x*(p[RADIUS] if o.get('m_bProportional') else 1) for x in q]; p['x']=[a+b for a,b in zip(p['x'],out(A[0],q) if o.get('m_bLocalCoords') else q)]
            if first is not None and any(o['_class'].endswith('GlobalScale') for o in I): z=1-first*.5; p[RADIUS]*=z; p['x']=[a+(b-a)*z for a,b in zip(at,p['x'])]; p['v']=[a*z for a in p['v']]
            p['x0']=p['x'][:]; p['rnd']=R.random(); p['look']=[(tint(r.get('m_vecColorScale'),R),control(r.get('m_flRadiusScale',1),R,first),num(r.get('m_flAlphaScale',1),R)) for r in s.rend]; p['age']=p.get('born',0.)*p[LIFE]-(late[num_] if num_<len(late) and late[num_]>.02 else 0.); s.parts.append(p)
        m=next((o for o in s.ops if o['_class']=='C_OP_BasicMovement'),None); s.move=m is not None; s.g=vec((m or {}).get('m_Gravity'),R); s.drag=max(1e-3,1-num((m or {}).get('m_fDrag',0)))
        s.bounce=next((num(c.get('m_flBounceAmount',0)) or .3 for c in on(doc,'Constraints') if c['_class']=='C_OP_WorldTraceConstraint'),None)
        s.keep=next((num(c.get('m_flRadiusScale',1)) for c in on(doc,'Constraints') if c['_class']=='C_OP_WorldTraceConstraint'),0.) if s.full else 0.
    def grown(s,p,u):
        """How many times its first size a particle is, this far (u) through its life."""
        r=1.
        for o in s.ops:
            if o['_class']=='C_OP_InterpolateRadius': t0,t1=o.get('m_flStartTime',0),o.get('m_flEndTime',1); t=min(max((u-t0)/max(t1-t0,1e-6),0),1); b=num(o.get('m_flBias',.5)); r*=lerp(num(o.get('m_flStartScale',1)),num(o.get('m_flEndScale',1)),bias(t,b) if b!=.5 else t)
        return r
    def step(s,dt):
        s.clock+=dt
        for p in s.parts:
            p['age']+=dt
            if not s.move or p['age']>p[LIFE] or p['age']<0: continue
            k=s.drag**(dt*30); p['v']=[a*k+g*dt for a,g in zip(p['v'],s.g)]; p['x']=[a+b*dt for a,b in zip(p['x'],p['v'])]; h=dot([a-b for a,b in zip(p['x'],s.at)],s.n)-(s.keep*p[RADIUS]*s.grown(p,p['age']/max(p[LIFE],1e-4)) if s.keep else 0.)
            if s.bounce and h<0: q=dot(p['v'],s.n); q=min(q,0.) if s.keep else q; p['v']=[(a-(1+s.bounce)*q*b)*.8 for a,b in zip(p['v'],s.n)]; p['x']=[a-h*b for a,b in zip(p['x'],s.n)]
    def shapes(s,glow=.2):
        """What to draw now: dicts with kind trail, sprite or chip, place, size in units, colour, opacity, brightness, picture."""
        for p in s.parts:
            u=p['age']/max(p[LIFE],1e-4)
            if u>=1 or u<0: continue
            r,a,roll,fr=p[RADIUS],p[ALPHA],p[ROLL],p[FRAME]; more={39:1.,40:0.}
            for o in s.ops:
                k=o['_class'][5:]
                if k=='InterpolateRadius':
                    t0,t1=o.get('m_flStartTime',0),o.get('m_flEndTime',1); t=min(max((u-t0)/max(t1-t0,1e-6),0),1); b=num(o.get('m_flBias',.5)); r*=lerp(num(o.get('m_flStartScale',1)),num(o.get('m_flEndScale',1)),bias(t,b) if b!=.5 else t)
                elif k=='FadeOut': t=num(o.get('m_flFadeOutTimeMax',.25)); t=t if o.get('m_bProportional',True) else t/max(p[LIFE],1e-4); a*=min(1,(1-u)/max(t,1e-4))
                elif k=='FadeOutSimple': a*=min(1,(1-u)/max(num(o.get('m_flFadeOutTime',.25)),1e-4))
                elif k=='FadeInSimple': a*=min(1,u/max(num(o.get('m_flFadeInTime',.25)),1e-4))
                elif k=='FadeAndKill': a*=min(1,(1-u)/max(1-o.get('m_flStartFadeOutTime',.5),1e-4))
                elif k=='SetFloat':
                    f=o.get('m_nOutputField',3); q=o.get('m_InputValue') or {}; t=q.get('m_nType','') if isinstance(q,dict) else ''
                    if 'AGE' not in t: continue
                    x=num(q,None,u if 'NORMALIZED' in t else p['age']); add='ADD' in o.get('m_nSetMethod','')
                    if f==RADIUS: r=r+x if add else r*x if 'SCALE' in o.get('m_nSetMethod','') else x
                    elif f==ALPHA: a=a+x if add else a*x if 'SCALE' in o.get('m_nSetMethod','') else x
                    elif f==FRAME: fr=fr+x if add else x
                    elif f in more: more[f]=x
            trail,col=p[TRAIL],p[COLOR]
            for o in s.ops:
                k=o['_class'][5:]
                if k=='RampScalarLinearSimple':   # so much per second
                    f=o.get('m_nField',3); x=num(o.get('m_Rate',0))*p['age']; trail+=x*(f==TRAIL); fr+=x*(f==FRAME); r+=x*(f==RADIUS)
                elif k=='LerpScalar' and o.get('m_nFieldOutput',3)==TRAIL: trail=lerp(trail,num(o.get('m_flOutput',1)),min(max((u-o.get('m_flStartTime',0))/max(o.get('m_flEndTime',1)-o.get('m_flStartTime',0),1e-6),0),1))
                elif k=='ColorInterpolate' and s.fades: t0,t1=o.get('m_flFadeStartTime',0),o.get('m_flFadeEndTime',1); t=min(max((u-t0)/(t1-t0 if s.full and t1<t0 else max(t1-t0,1e-6)),0),1); col=tuple(lerp(a_,(255 if b_ is None else b_)/255,t) for a_,b_ in zip(col,(o.get('m_ColorFade') or [255]*3)[:3]))
            for R_,(c,rs,al) in zip(s.rend,p['look']):
                k=R_['_class'][5:]; bloom=bool(R_.get('m_bOnlyRenderInEffectsBloomPass')); add='_ADD' in R_.get('m_nOutputBlendMode','') or bloom and 'LIGHTEN' in R_.get('m_nOutputBlendMode',''); tex=texture(R_)
                ramp=next(([(q['m_flPosition'],tuple(z/255 for z in q['m_Color'][:3])) for q in t['m_Gradient']['m_Stops']] for t in (R_.get('m_vecTexturesInput') or []) if t.get('m_bReplaceTextureWithGradient') and 'COLOR_LOOKUP' in t.get('m_nTextureType','') and (t.get('m_Gradient') or {}).get('m_Stops')),None)
                ctl=next((t.get('m_TextureControls') or {} for t in (R_.get('m_vecTexturesInput') or []) if t.get('m_hTexture')),{}); lum=any('RGBALPHA' in t.get('m_nTextureChannels','') for t in (R_.get('m_vecTexturesInput') or [])[:1]); add=add or bloom and (lum or s.full); own=1.
                if s.full and ramp: ramp,own=ramps(R_,s.clock)
                chan=((R_.get('m_vecTexturesInput') or [{}])[0].get('m_nTextureChannels','').split('_MIX_')[-1] if s.full else ''); d=dict(wisps=wisps(R_,p['age'],p['rnd'],more[39],more[40]) if s.wisps else None,soft=num(R_.get('m_flFeatheringMaxDist',0)) if '_FEATHERING_ON' in R_.get('m_nFeatheringMode','') else 0.,chan=chan if chan in('RALPHA','A') else '',rampmix=own,grey=num(R_.get('m_flDesaturation',0)) if s.full else 0.,lum=lum,bloom=bloom,flip=num(ctl.get('m_flFinalTextureScaleV',1))<0,ramp=ramp,x=p['x'],r=r*rs,a=min(1,a*al),c=tuple(x*y for x,y in zip(col,c)),power=num(R_.get('m_flOverbrightFactor',1))*(glow if bloom else 1)*(1+num(R_.get('m_flAddSelfAmount',0)) if s.fades and (add or s.full) else 1),add=add,tex=tex,seq=int(p[SEQ]),frame=(fr%1 if 'MANUAL' in R_.get('m_nAnimationType','') else u),roll=math.radians(roll),rnd=p['rnd'],fresh=p['age'],lit=min(max(num(R_.get('m_flDiffuseAmount',1))-num(R_.get('m_flSelfIllumAmount',0)),0),1),small=num(R_.get('m_flMinSize',0)),big=num(R_.get('m_flMaxSize',5000)),fade=(num(R_.get('m_flStartFadeSize',1e9)),num(R_.get('m_flEndFadeSize',2e9))))
                if k=='RenderTrails':
                    if 'm_nPrevPntSource' in R_: w=[(a_-b_)*min(trail,1) for a_,b_ in zip(p['x'],s.at)]   # drawn back towards the hit
                    else: w=[v*trail for v in p['v']]
                    l=math.sqrt(dot(w,w)); L=min(l*num(R_.get('m_flLengthScale',1))*min(1,p['age']/max(R_.get('m_flLengthFadeInTime',0),1e-6)),num(R_.get('m_flMaxLength',2000))); L=max(L,num(R_.get('m_flMinLength',0)))
                    if l<1e-4 or L<.02: continue
                    yield dict(d,kind='trail',tail=[a_-b_*L/l for a_,b_ in zip(p['x'],w)],taper=num(R_.get('m_flRadiusTaper',1)),head=num(R_.get('m_flRadiusHeadTaper',1)),ends=[(tint(R_.get(f'm_vec{e}ColorScale'),None),num(R_.get(f'm_fl{e}AlphaScale',1))) for e in('Head','Tail')])
                elif k=='RenderSprites': yield dict(d,kind='sprite',flat='ALIGN_TO_NORMAL' in R_.get('m_nOrientationType','') or 'WORLD_Z' in R_.get('m_nOrientationType',''))
                elif k=='RenderModels': yield dict(d,kind='chip')
def tree(name,read,skip=('hit_darken','_cheap'),seen=None):
    """The file and all it sets off."""
    seen=seen if seen is not None else []
    if name in seen or any(k in name for k in skip): return seen
    d=read(name); seen.append(name)
    for c in on(d,'Children'): c.get('m_ChildRef') and tree(c['m_ChildRef'],read,skip,seen)
    return seen
def choice(name,read,R,skip=(),always=False):
    """The files one shot sets off: where a file says to pick some of its children at random, a new pick each time."""
    if any(k in name for k in skip): return []
    d=read(name); C=[c['m_ChildRef'] for c in on(d,'Children') if c.get('m_ChildRef')]; G={}
    for o in on(d,'PreEmissionOperators')+on(d,'Operators'):
        if 'ChooseRandomChildrenInGroup' in o['_class']: G[o.get('m_nChildGroupID',1)]=int(num(o['m_flNumberOfChildren'],R)) if 'm_flNumberOfChildren' in o else 1
    g=[read(c).get('m_nGroupID',0) for c in C]; keep=[i for i,x in enumerate(g) if x not in G]
    for x,n in G.items(): m=[i for i,y in enumerate(g) if y==x and not (always and 'empty_gp' in C[i])]; keep+=R.sample(m,min(n,len(m)))
    return [name]+[f for i in sorted(keep) for f in choice(C[i],read,R,skip)]
