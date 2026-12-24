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
    p=os.path.join(take,'frames.csv'); R=list(csv.DictReader(open(p,encoding='utf-8-sig')))
    with open(p,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,list(R[0])); w.writeheader(); [w.writerow({**r,'demo_tick':int(r['demo_tick'])-ahead}) for r in R]
