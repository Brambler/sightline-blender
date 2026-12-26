"""A molotov's fire from CS2's own particle files: many small, nearly white flames on the ground, in place of the importer's ribbons.
Where each patch burns and from when comes from the demo. CS2 plays three kinds of flame on every patch, two more on the ground between patches
and one round the edge; how many, how big, how fast and what colour comes from the files, the dice are ours. The burst when a bottle breaks is
in the files too. The light on the ground, the gun and the players is a lamp of our own: CS2 lays a glow on the ground that isn't in the recording."""
import bpy,json,math,os,random
import impacts,fx_sim as F
from smoke_shape import lamplit
from mathutils import Vector
U=.0254; FX='particles/inferno_fx/'; PATCH=('child_flame01a','child_flame03a'); BETWEEN=('groundfire_main_center','groundfire_main_fancy'); EDGE=('groundfire_outline',); NOT=('incendiary_groundfire_main_fancy',)   # in the game's folder, but its fire doesn't use it
SKIP=('debris.','_light','decal','distort'); LASTS={'molotov_':7.,'incendiary_':5.5}; LAYERS=512   # LASTS: seconds a fire burns, measured in the demo (the files get the number from the game). LAYERS: a look through a whole fire crosses hundreds of flames, and past the limit Cycles draws black
FILL,EDGE_,SPREAD=71,70,60.
LIFT,EDGE_LIFT,EDGE_IN=4.,2.,(-15.,-5.)   # from the files the flames hang on (groundfire_filltest, groundfire_outlineset): how far over the ground a flame starts, and how fast the edge's leave, inwards. The first file also throws its points up at 100, but puts them on the ground after that: beside CS2's picture its flames don't rise
SHARE,OLD,STRENGTH=27,2.,16   # attribute 27: how far the fire is through its life
def starts(file):
    """{entity: tick its bottle broke in the picture}, from the recording's own events. The journal can be most of a second ahead of the picture."""
    out={}
    if os.path.exists(file):
        for l in open(file,encoding='utf-8'):
            if 'inferno_startburn' in l:
                for e in json.loads(l).get('events',()):
                    if e.get('kind')=='inferno_startburn': out[str(e['entityid'])]=e['eventTick']
    return out
def patches(file,first,last,dt):
    """{fire: (first frame, [(place in units, first frame, last frame)])}. Frame 1 is tick `first`; frames before it are below 1. A row stands until the next one."""
    rows=json.load(open(file,encoding='utf-8-sig')).get('frames',[]); live={}; done=[]; born=starts(os.path.join(os.path.dirname(file),'scene.jsonl')); early=rows[0]['tick']-first+1 if rows else 1
    for row in rows:
        f=row['tick']-first+1
        if f>last: break
        now={c['id']:tuple(c['position']) for c in row.get('fires',())}
        for k in [k for k in live if k not in now]: p,a=live.pop(k); done.append((k,p,a,f-1))
        for k,p in now.items(): live.setdefault(k,(p,f))
    done+=[(k,p,a,last) for k,(p,a) in live.items()]; F_={}; out={}
    for k,p,a,b in done: F_.setdefault(k.rsplit('-',1)[0],[]).append((int(k.rsplit('-',1)[1]),p,a,b))
    for k,C in F_.items():
        t=born.get(k.split('-')[0]); C.sort(); a0=min(c[2] for c in C); f0=t-first+1 if t is not None else a0 if a0>max(early,1) else 1-round(OLD/dt)
        cells=[(p,max(a if a>early else f0,f0+round(min(n*.05,.7)/dt)),b) for n,(_,p,a,b) in enumerate(C)]; cells=[c for c in cells if c[2]>=max(c[1],1) and c[1]<=last]
        if cells: out[k]=(f0,cells)
    return out
class Blast(F.Burst): full=True
def cooling(age,E):
    """(brightness, opacity) of a burst's fireball this many seconds after the bottle broke. White-hot, then dark smoke, then gone, as in the recording:
    yellow at .5 s, black smoke at .67, nearly gone at .9. The files leave the cards their full light until they die, up to 1.5 s."""
    a,b=E['cools']; c,d=E['gone']; return .003**min(max((age-a)/(b-a),0),1),1-min(max((age-c)/(d-c),0),1)
class Flame(Blast):
    """One flame. The files start it with settings that hang on the fire's age, its own place and its parent; those are read here."""
    def __init__(s,doc,at,out,R,age,size,middle,lasts=7.,speed=0.):
        s.doc,s.at,s.n,s.fades,s.first,s.bounce,s.clock=doc,at,[0,0,1],True,None,None,age; s.ops,s.rend=F.on(doc,'Operators'),F.on(doc,'Renderers'); c=doc.get('m_ConstantColor')
        p={'x':list(at),'v':[z*speed for z in out],F.LIFE:F.num(doc.get('m_flConstantLifespan',1)),F.RADIUS:size or F.num(doc.get('m_flConstantRadius',5)),F.ROLL:0.,F.ALPHA:1.,F.COLOR:tuple(x/255 for x in c[:3]) if c else (1,1,1),F.SEQ:0,F.TRAIL:.1,F.FRAME:0.,SHARE:min(max(age,0)/lasts,1)}; n=out
        for o in F.on(doc,'Initializers'):
            k=o['_class'][7:]; way=o.get('m_nSetMethod','')
            if k=='InitFloat':
                f=o.get('m_nOutputField',3); q=o.get('m_InputValue'); t=q.get('m_nType','') if isinstance(q,dict) else ''
                if any(x in t for x in('CONTROL_POINT','SPEED','NOISE')): continue
                x=F.num(q,R,age,p); p[f]=p.get(f,1.)*x if 'SCALE' in way else p.get(f,0.)+x if 'ADD' in way else x
            elif k=='CreateWithinSphereTransform':
                b=F.vec(o.get('m_vecDistanceBias'),R,(1,1,1)); d=[R.gauss(0,1)*z for z in b]; l=math.sqrt(F.dot(d,d)) or 1; r=F.lerp(F.num(o.get('m_fRadiusMin'),R,age),F.num(o.get('m_fRadiusMax'),R,age),math.sqrt(R.random())); p['x']=[a+r*z/l for a,z in zip(p['x'],d)]
                p['v']=[a+R.uniform(*sorted(z)) for a,z in zip(p['v'],zip(F.vec(o.get('m_LocalCoordinateSystemSpeedMin'),R),F.vec(o.get('m_LocalCoordinateSystemSpeedMax'),R)))]
            elif k=='SetAttributeToScalarExpression':   # only one use in these files: how old the fire is, shared by how long it lasts, along a curve. The flames grow smaller by it
                if o.get('m_nExpression')=='SCALAR_EXPRESSION_DIVIDE' and o.get('m_nOutputField')==SHARE: p[SHARE]=F.num(dict(o.get('m_flOutputRemap') or {},m_nType='PF_TYPE_COLLECTION_AGE'),None,p[SHARE])
            elif k=='RandomSequence': p[F.SEQ]=R.randint(*sorted((o.get('m_nSequenceMin',0),o.get('m_nSequenceMax',0))))
            elif k=='RandomColor': t=R.random(); p[F.COLOR]=tuple(F.lerp(x,y,t)/255 for x,y in zip(*[(o.get(m) or [255]*3)[:3] for m in('m_ColorMin','m_ColorMax')]))
            elif k=='PositionOffset': q=[R.uniform(*sorted(z)) for z in zip(F.vec(o.get('m_OffsetMin'),R),F.vec(o.get('m_OffsetMax'),R))]; p['x']=[a+z*(p[F.RADIUS] if o.get('m_bProportional') else 1) for a,z in zip(p['x'],q)]
            elif k=='PositionPlaceOnGround': p['x'][2]=at[2]+F.num(o.get('m_flOffset'))
            elif k=='InitVec' and o.get('m_nOutputField')==21: n=[a*z for a,z in zip(out,o['m_InputValue'].get('m_vVectorAttributeScale',[1,1,1]))]
            elif k=='VelocityFromNormal': v=R.uniform(*sorted((o.get('m_fSpeedMin',0),o.get('m_fSpeedMax',0)))); p['v']=[a+z*v for a,z in zip(p['v'],n)]
            elif k=='DistanceToCPInit':
                f=o.get('m_nFieldOutput',3); a,b=[F.num(o.get('m_flInput'+z,d)) for z,d in(('Min',0),('Max',128))]; t=min(max((middle-a)/((b-a) or 1),0),1); p[f]*=F.lerp(F.num(o.get('m_flOutputMin',0)),F.num(o.get('m_flOutputMax',1)),t)
            elif k=='GlobalScale': p[F.RADIUS]*=F.num(o.get('m_flScale',1))
        m=next((o for o in s.ops if o['_class']=='C_OP_BasicMovement'),{}); s.move=True; s.g=F.vec(m.get('m_Gravity'),R); s.drag=max(1e-3,1-F.num(m.get('m_fDrag',0))); s.most=next((F.num(o.get('m_flMaxVelocity')) for o in s.ops if o['_class']=='C_OP_MaxVelocity'),1e9)
        for o in F.on(doc,'ForceGenerators'):
            if o['_class']=='C_OP_PerParticleForce': s.g=[a+z for a,z in zip(s.g,[F.num((o['m_vForce']or{}).get('m_FloatComponent'+c),None,0.,p) if isinstance((o['m_vForce'] or {}).get('m_FloatComponent'+c),dict) else 0. for c in 'XYZ'])]
        s.limits=[(F.num(o.get('m_flOutputMin',0)),F.num(o.get('m_flOutputMax',1))) for o in s.ops if o['_class']=='C_OP_ClampScalar' and o.get('m_nFieldOutput',3)==3]
        p['x0']=p['x'][:]; p['rnd']=R.random(); p['age']=0.; p['look']=[(F.tint(r.get('m_vecColorScale'),R),F.num(r.get('m_flRadiusScale',1),R) if 'm_flRadiusScale' in r else 1.,F.num(r['m_flAlphaScale'],R,age) if 'm_flAlphaScale' in r else 1.) for r in s.rend]; s.parts=[p]; s.life=p[F.LIFE]
    def step(s,dt):
        super().step(dt); p=s.parts[0]; l=math.sqrt(F.dot(p['v'],p['v']))
        if l>s.most: p['v']=[a*s.most/l for a in p['v']]
def halo(at,r,c,a):
    """The glow CS2's bloom leaves round something bright."""
    return dict(kind='sprite',drape=True,x=list(at),r=r,a=a,c=c,power=1.,add=True,tex='soft',seq=0,frame=0.,roll=0.,rnd=0.,fresh=0.,lit=0.,small=0.,big=1e9,fade=(1e9,2e9),flip=False,ramp=None,lum=False,bloom=False,blood=True,flat=False)
def from_demo(fires,first,last):
    """The same from the demo itself: exact ticks, and the first patch of each fire, which the journal leaves out."""
    out={}
    for x in fires:
        cells=[(tuple(c['at']),c['first']-first+1,c['last']-first+1) for c in x['patches']]
        if cells and max(b for _,_,b in cells)>=1 and cells[0][1]<=last: out['%s-%s'%(x['entity'],x['serial'])]=(min(a for _,a,_ in cells),[c for c in cells if c[2]>=1 and c[1]<=last])
    return out
def spots(P,R,lies=None):
    """Where a fire burns: its patches, the ground they cover, and its edge. (place, away from the middle, distance from the middle, size, first, last)
    CS2 gives its files three lists of points. Their own example (fire_core, fire_filler and fire_edge.vsnap, four patches) shows how they are made: 71 points round
    each patch, evenly far from 0 to 60 units, so close together in its middle; a point's strength is 1-distance/60 and its size 30 times that, at least 10. The
    edge is about 70 points on the same circles, where no other patch burns. The files hold 500 and 400 points at most, so in a big fire a patch gets fewer.
    Every point of a patch faces the way its ground does, so its flames go straight up. (The example's four patches face four ways of their own; facing them away
    from the fire's middle drew all flames together there.)
    lies: (patch, point) to the point on the ground, or None behind a wall or over a drop."""
    mid=list(P[0][0])   # the first patch is where the bottle broke, and the files make the flames near it taller
    def spot(x,a,b,size): d=[x[0]-mid[0],x[1]-mid[1],0.]; l=math.hypot(d[0],d[1]); return (x,[z/l for z in d] if l>1 else [0.,0.,1.],l,size,a,b)
    core=[spot(p,a,b,0) for p,a,b in P]; fill=[]; edge=[]; most=lambda n,all_: min(n,all_/len(P))
    def some(n): return int(n)+(R.random()<n%1)
    for i,(p,a,b) in enumerate(P):
        for _ in range(some(most(FILL,500))):
            d,t=R.random(),R.random()*math.tau; x=[p[0]+SPREAD*d*math.cos(t),p[1]+SPREAD*d*math.sin(t),p[2]]; x=lies(p,x) if lies else x
            if x: fill.append((x,[0.,0.,1.],math.dist(x[:2],mid[:2]),max(10.,30.*(1-d)),a,b))
        for _ in range(some(most(EDGE_,400))):
            t=R.random()*math.tau; x=[p[0]+SPREAD*math.cos(t),p[1]+SPREAD*math.sin(t),p[2]]
            if any(math.dist(x[:2],q[:2])<SPREAD-.6 and min(b,d)>max(a,c) for j,(q,c,d) in enumerate(P) if j!=i): continue
            x=lies(p,x) if lies else x
            if x: edge.append((x,[math.cos(t),math.sin(t),0.],math.dist(x,mid),0,a,b))
    return core,fill,edge,mid
def plume(core):
    """CS2 hangs the tall gas flames on the fire as a whole, once, in its middle; only the low flames sit on every patch."""
    return [(*core[0][:4],min(c[4] for c in core),max(c[5] for c in core))] if core else []
def add(scene,file,files,Q,E,extras=None,tell=None,light=None,only=None):
    """file: the recording's smoke-journal.json. extras: JSON from the demo that says which fires an incendiary grenade made. Q: settings impacts, E: settings fire. light: CS2's stored light at a point against daylight's (smoke_shape.near_at). only: just these frames, for a test. Returns the number of fires."""
    from blender_take import source_position,SOURCE_TO_BLENDER
    N=scene.frame_end; dt=1/scene.render.fps; K=json.load(open(extras)).get('fires',[]) if extras and os.path.exists(extras) else []
    P=from_demo(K,scene['mvm_demo_in_tick']-scene.get('ticks_ahead',1),N) if K and all('patches' in x for x in K) else patches(file,scene['mvm_demo_in_tick'],N,dt)
    if not P: return 0
    old=[o for o in scene.objects if (o.get('mvm_vpcf') or '').startswith(FX+'molotov_') and any(k in o['mvm_vpcf'] for k in PATCH)]
    for o in old: o.hide_render=True; o.animation_data_clear(); o.hide_render=True   # the importer's own flames
    turn=SOURCE_TO_BLENDER.to_3x3(); back=turn.inverted(); at=impacts.camera_path(scene); R=random.Random(E['seed']); doc={}
    sort={'%s-%s'%(x['entity'],x['serial']):'incendiary_' if x['incendiary'] else 'molotov_' for x in K}   # CS2 draws the two with files of their own
    col=bpy.data.collections.new('Recorded fire flames'); (scene.collection.children.get('Effects') or scene.collection).children.link(col); born=[]; bursts=[]; lamps=[]
    def metres(v): return turn@Vector(v)
    def source_view(at,t):
        """Which way the camera looks, in game space."""
        return back@-at(min(max(int(t),1),N)).to_3x3().col[2]
    ground=impacts.Solid(scene,[source_position(p) for _,cells in P.values() for p,_,_ in cells]) if E['soft'] else None
    def lies(p,x):
        """The files put every point on the ground below it. One behind a wall, or with no ground near its patch's height, isn't there."""
        a=source_position((p[0],p[1],p[2]+15)); d=source_position((x[0],x[1],p[2]+15))-a; tree=ground.tree
        if d.length>1e-6 and tree.ray_cast(a,d.normalized(),d.length)[0]: return None
        hit=tree.ray_cast(a+d,Vector((0,0,-1)),60*U)[0]; return [x[0],x[1],p[2]+15-(a.z-hit.z)/U] if hit else None
    lies=lies if ground and ground.tree else None; room={}   # how much brighter each fire is for being indoors
    for key,(f0,cells) in sorted(P.items()):
        core,fill,edge,mid=spots(cells,random.Random(key),lies); near=light(source_position(mid)) if light else (1.,)*3; room[key]=1+(E['indoors']-1)*lamplit(near); print('ONE fire',key,'light there',[round(float(x),2) for x in near],'%.2f times as bright'%room[key])
        own_=sort.get(key,'molotov_'); doc.update({own_+k:files.read(FX+own_+k+'.vpcf') for k in(*PATCH,*BETWEEN,*EDGE) if own_+k not in doc})
        for kinds,S,own in((PATCH,plume(core),True),(BETWEEN,fill,False),(EDGE,edge,False)):
            for k in (own_+z for z in kinds if own_+z not in NOT):
                e=next(e for e in F.on(doc[k],'Emitters')); n_=e.get('m_flEmissionDuration'); stop=n_.get('m_flMultFactor',1.)*LASTS[own_] if isinstance(n_,dict) and n_.get('m_nType')=='PF_TYPE_CONTROL_POINT_COMPONENT' else 1e9; per=E['fill'] if S is fill else E['edge'] if S is edge else 1.
                for x,out,d,size,a,b in S:
                    t=max(a,1-1.6/dt)+R.random()*.1/dt   # what already burns in the first frame started before it
                    while t<=b:
                        far=1. if S is not edge else min(max((.5-sum(z*w for z,w in zip(source_view(at,t),out)))/.5,0),1)   # the edge on the far side, seen from inside the fire, isn't drawn
                        age=(t-f0)*dt; rate=F.num(e.get('m_flEmitRate'),None,age)*(F.num(e['m_flScalePerParentParticle']) if 'm_flScalePerParentParticle' in e else 1.)*per
                        if rate<=.01 or age>stop: break
                        y,speed=([x[0]+R.uniform(-5,5),x[1]+R.uniform(-5,5),x[2]+LIFT],0.) if S is fill else ([x[0],x[1],x[2]+EDGE_LIFT],R.uniform(*EDGE_IN)) if S is edge else (x,0.)
                        if far>=1 or R.random()<far: born.append((t,k,y,out,d,size,age,b,room[key],LASTS[own_],speed))
                        t+=R.uniform(.6,1.4)/(rate*dt)
        if f0>1-2/dt and E['burst']: bursts.append((f0,mid,own_))
        lamps.append((key,cells,mid))
    born.sort(key=lambda b:b[0]); live=[]; i=0; mats={}; drawn=most=0
    for f,mid,own_ in bursts:
        names=[n for n in files.tree(FX+own_+'explosion.vpcf') if not any(k in n for k in SKIP)]; live+=[(f,None,Blast(files.read(n),mid,[0,0,1],[0,0,1],R,{0:((1,0,0),(0,1,0),(0,0,1))},True)) for n in names]
    def place(s):   # the files are in game space, impacts.draw wants the scene's axes
        for k in('x','tail'):
            if k in s: s[k]=list(turn@Vector(s[k]))
        return s
    for f in range(1,N+1):
        if tell and f%10==1: tell('Building the flames, frame %d of %d'%(f,N))   # ten minutes for a big fire up close
        while i<len(born) and born[i][0]<=f:
            t,k,x,out,d,size,age,end,z_,lasts,speed=born[i]; z=Flame(doc[k],x,out,R,age,size,d,lasts,speed); z.name=k; z.room=z_; live.append((t,end,z)); i+=1; back=(f-t)*dt
            if f==1:
                while back>0: z.step(min(back,.02)); back-=.02
        S=[]; keep=[]
        for t,end,z in live:
            if end is None:
                if f<t: keep.append((t,end,z)); continue
                n=(max(1,round((1-t)*4)) if f==1 else 1)*8   # a burst before the first frame is caught up
                for _ in range(n): z.step((1-t)*dt/n if f==1 and t<1 else dt*(.5 if f==t else 1)/n)
                T=z.shapes(E['glow']); gone=1.; on=(f-t)*dt<4
            else:
                if f>1 or t>=1: [z.step(dt/3) for _ in range(3)]
                on=z.parts[0]['age']<z.life; gone=min(1,max(0,1-(f-end)*dt/.35)); T=z.shapes(E['glow']) if on and gone>0 else ()
            if on and gone>0: keep.append((t,end,z))
            kind_=getattr(z,'name','')
            for s in T:
                if s['bloom'] and not E['glow']: continue
                r=s['r']; heat,left=cooling((f-t)*dt,E) if end is None and s['lit']<.5 else (1.,1.)
                for a,b in getattr(z,'limits',()): r=min(max(r,a),b)
                # The edge's first layer is blended, not added, but adds itself on top (m_flAddSelfAmount): in CS2's picture a faint glow. As a solid card it was a pale flake
                solid=1. if end is None or s['lit']>=.5 else 1-E['clear']; S.append((place(dict(s,blood=True,add=s['add'] or 'outline' in kind_,c=tuple(x*y for x,y in zip(s['c'],E['tint'])) if 'outline' not in kind_ and end is not None else s['c'],r=r*(E['burst_size'] if end is None else E['size'])*(E['ground_size'] if 'groundfire_main' in kind_ else 1.),a=min(1,s['a']*gone*solid)*left,power=s['power']*heat*(1. if s['lit']>=.5 else E['burst_strength'] if end is None else E['strength']*z.room*(E['edge_strength'] if 'outline' in kind_ else 1.)/solid))),light_))
        live=keep
        if E['halo']:
            for f0,mid,own_ in bursts:
                t=(f-f0)*dt
                if 0<=t<1.4: g=min(1,t/.25)*min(1,(1.4-t)/.8); c=(.55,1.,.95) if own_=='incendiary_' and t<.3 else (1.,.93,.75); S.append((place(halo((mid[0],mid[1],mid[2]+45),60+240*min(1,t/.4),c,.5*g*E['halo'])),light_))
            for key,cells,mid in lamps:
                on=[p for p,a,b in cells if a+.4/dt<=f<=b]
                for p in on: S.append((place(halo((p[0],p[1],p[2]+22),95.,(1.,.8,.55),.02*E['halo'])),light_))
        if not S or only and f not in only: continue
        z=impacts.draw(S,at(f),files,mats,dict(Q,sparks=1.,pull=E['pull'],solid=ground),name='Fire')
        if z: o=bpy.data.objects.new('Fire flames %d'%f,z[0]); o.location=z[1]; col.objects.link(o); impacts.plain(o); impacts.show(o,f,f); drawn+=1; most=max(most,len(z[0].polygons))
    for key,cells,mid in lamps if E['light'] else ():
        L=bpy.data.lights.new('Fire light '+key.split('-')[0],'POINT'); L.color=E['light_color']; L.specular_factor=E['shine']; o=bpy.data.objects.new(L.name,L); far=max((math.dist(mid,p) for p,_,_ in cells),default=0); L.shadow_soft_size=max(.3,far*U*.6); o.location=source_position((mid[0],mid[1],mid[2]+E['light_up'])); col.objects.link(o); o.visible_camera=False; r=random.Random(key); a_=1.
        for f in range(1,N+1):
            on=sum(min(1,(f-a+1)*dt/.4)*(1 if f<=b else max(0,1-(f-b)*dt/.35)) for _,a,b in cells if f>=a)
            if f%3==1: a_=r.uniform(1-E['flicker'],1+E['flicker'])
            if f%3==1 or f==N: L.energy=E['light']*on*a_; L.keyframe_insert('energy',frame=f)
    scene.cycles.transparent_max_bounces=max(scene.cycles.transparent_max_bounces,LAYERS); print('ONE fire: fires',len(P),'patches',sum(len(c) for _,c in P.values()),'from',[f for f,_ in P.values()],'flames',len(born),'bursts',len(bursts),'frames',drawn,'most faces',most,'map faces round it',ground.faces if ground else 0,'importer flames hidden',len(old)); return len(P)
light_=[(.35,)*3]*6
