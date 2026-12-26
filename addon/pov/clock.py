"""Which demo tick a recorded frame really shows. CS2 names its frames up to about 60 ticks ahead of what is on them, by a number that differs from
one recording to the next (54 and 56 in two recordings on 2026-12-24). Sightline knows where the player's eyes are at every tick, so the recorded
view is laid over that and the names are put right. Everything read from the demo itself (smoke, fire, bullets) then fits as it is."""
import csv,json,math,os,re
MOST=128; NEAR=(1.5,8.)   # ticks to try; how far apart the two views may be on average, in degrees and units
ALIKE=.02   # fits closer than this are equally good
def measure(frames,poses):
    """frames: the recording's frames.csv. poses: Sightline's camera.csv, one row a frame with its tick. Returns (ticks the names are ahead, degrees, units)."""
    want=[(float(r['tick']),*(float(r[k]) for k in('x','y','z','yaw'))) for r in csv.DictReader(open(poses,encoding='utf-8-sig'))]
    got={int(r['demo_tick']):tuple(float(r[k]) for k in('camera_x','camera_y','camera_z','yaw')) for r in csv.DictReader(open(frames,encoding='utf-8-sig'))}; found=[]
    for ahead in range(-MOST,MOST+1):
        E=[(abs((yaw-got[round(t)+ahead][3]+180)%360-180),math.dist((x,y,z),got[round(t)+ahead][:3])) for t,x,y,z,yaw in want if round(t)+ahead in got]
        if len(E)>=.9*len(want): d,u=(sum(e[i] for e in E)/len(E) for i in(0,1)); found.append((d/NEAR[0]+u/NEAR[1],ahead,d,u))
    if not found: raise ValueError('the recording is too short for this shot')
    # Someone standing still fits many numbers. Of those it's the one nearest to how far the first frame is named after the first tick asked for,
    # which was the same number in the recordings measured.
    try: guess=min(got)-int(json.load(open(os.path.join(os.path.dirname(frames),'manifest.json'),encoding='utf-8-sig'))['startTick'])
    except(OSError,KeyError,ValueError): guess=0
    best=min(found)[0]; _,ahead,d,u=min((f for f in found if f[0]<=best+ALIKE),key=lambda f:abs(f[1]-guess))
    if d>NEAR[0] or u>NEAR[1]: raise ValueError(f"the recording doesn't show this shot: at best {d:.1f} degrees and {u:.0f} units off")
    missing=round(want[-1][0])+ahead-max(got)
    if missing>2: raise ValueError(f'the recording stops {missing} ticks before the shot does')
    return ahead-max(missing,0),d,u
def rows(take): return list(csv.DictReader(open(os.path.join(str(take),'frames.csv'),encoding='utf-8-sig')))
def whole(take,first,last,ahead):
    """Is every tick of the shot (both included) in the recording? `ahead`: how far its names are ahead, as Sightline found it. Its own word
    `status` doesn't count: one that ends at the player's death says failed and holds all the same what is needed."""
    got={int(r['demo_tick'])-ahead for r in rows(take)}; lost=[t for t in range(first,last+1) if t not in got]
    if lost: raise ValueError(f"the recording lacks {len(lost)} of the shot's {last+1-first} ticks")
def settle(take):
    """Make a working copy whole: a recording that broke off can end with half a line, or have a row or a picture more in one file than in another."""
    p=os.path.join(take,'scene.jsonl'); head,L=None,[]
    for l in open(p,encoding='utf-8'):
        try: r=json.loads(l)
        except ValueError: break
        if head is None: head=l
        else: L.append((int(r['frame']),l))
    R=[r for r in rows(take) if all(r.get(k) not in(None,'') for k in('demo_tick','camera_x','camera_y','camera_z','pitch','yaw','roll','fov'))]; n=min(len(R),len(L))
    open(p,'w',encoding='utf-8',newline='\n').write(head.rstrip('\n')+'\n'+''.join(l.rstrip('\n')+'\n' for _,l in L[:n])); write(take,R[:n])
    m=os.path.join(take,'manifest.json'); d=json.load(open(m,encoding='utf-8-sig')); d.update(status='completed',framesWritten=n); json.dump(d,open(m,'w',encoding='utf-8')); return n
def write(take,R):
    with open(os.path.join(take,'frames.csv'),'w',encoding='utf-8',newline='') as f: w=csv.DictWriter(f,list(R[0]),extrasaction='ignore'); w.writeheader(); w.writerows(R)
def cameras(take):
    """The recorded camera, a row a picture: tick, origin, and view and projection as in the hook's camera.json (rows first, looking down -z),
    which a recording that broke off doesn't have. CS2's field of view is the width of a 4:3 picture."""
    try: d=json.load(open(os.path.join(str(take),'manifest.json'),encoding='utf-8-sig')); wide=d['width']/d['height']
    except(OSError,KeyError,ValueError): wide=16/9
    out=[]
    for r in rows(take):
        try: x,y,z,p,w,o,fov=(float(r[k]) for k in('camera_x','camera_y','camera_z','pitch','yaw','roll','fov'))
        except(TypeError,ValueError): break
        sp,cp,sy,cy,sr,cr=(f(math.radians(a)) for a in(p,w,o) for f in(math.sin,math.cos))
        ahead=(cp*cy,cp*sy,-sp); right=(-sr*sp*cy+cr*sy,-sr*sp*sy-cr*cy,-sr*cp); up=(cr*sp*cy+sr*sy,cr*sp*sy-sr*cy,cr*cp); e=(x,y,z); high=4/3/math.tan(math.radians(fov)/2); V=[]
        for a in(right,up,tuple(-v for v in ahead)): V+=[*a,-sum(i*j for i,j in zip(a,e))]
        out.append(dict(tick=int(r['demo_tick']),origin=e,view=V+[0,0,0,1],projection=[high/wide,0,0,0,0,high,0,0,0,0,-1,-1,0,0,-1,0]))
    return out
HELD,LEAP=4,12.   # ticks; units: how far the eye goes in one tick when CS2's camera leaves a dead player (24 measured). Running is 4
def hold(take,last):
    """A shot up to a player's death: at the tick the demo still has them alive, CS2's camera can be outside already, looking at their back. From there on
    a working copy keeps the picture before. Only at the shot's end, and only where somebody dies as the camera leaps. Returns the ticks held."""
    R=rows(take); p=os.path.join(take,'scene.jsonl'); head,*L=[l for l in open(p,encoding='utf-8') if l.strip()]; L=[json.loads(l) for l in L]; eye=lambda r:[float(r['camera_'+a]) for a in 'xyz']
    if len(R)!=len(L): return 0
    for i in range(1,len(L)):
        if last-HELD<L[i]['tick']<=last and any(e.get('kind')=='player_death' for e in L[i].get('events',())) and math.dist(eye(R[i]),eye(R[i-1]))>LEAP: break
    else: return 0
    for k in range(i,len(L)):
        R[k]={**R[i-1],**{a:R[k][a] for a in('frame_index','demo_tick','demo_time') if a in R[k]}}; L[k]={**L[i-1],**{a:L[k][a] for a in('frame','tick','assets','events') if a in L[k]}}
    open(p,'w',encoding='utf-8',newline='\n').write('\n'.join([head.rstrip(),*(json.dumps(l,separators=(',',':')) for l in L)])+'\n'); write(take,R); return last-L[i]['tick']+1
def starts(file,kind='inferno_startburn',by=math.inf):
    """{entity: tick its bottle broke, or its smoke went off, in the picture}, from the recording's own events. The journal can be most of a second ahead of the picture.
    The last one up to the tick `by`: CS2 gives a number that is free again to something else."""
    out={}
    if os.path.exists(file):
        for l in open(file,encoding='utf-8'):
            if kind in l:
                for e in json.loads(l).get('events',()):
                    if e.get('kind')==kind and 'entityid' in e and 'eventTick' in e and e['eventTick']<=by: out[str(e['entityid'])]=e['eventTick']
    return out
def rename(take,ahead):
    """Take `ahead` off every tick in a working copy of a recording: scene.jsonl and frames.csv."""
    if not ahead: return
    p=os.path.join(take,'scene.jsonl'); out=[]
    for l in open(p,encoding='utf-8'):
        r=json.loads(l)
        if 'tick' in r: r['tick']-=ahead
        for e in r.get('events',()):
            if 'eventTick' in e: e['eventTick']-=ahead
        out.append(json.dumps(r,separators=(',',':')))
    open(p,'w',encoding='utf-8',newline='\n').write('\n'.join(out)+'\n')
    write(take,[{**r,'demo_tick':int(r['demo_tick'])-ahead} for r in rows(take)])
