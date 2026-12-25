"""Which way did the other players' bullets miss? The demo doesn't say, but CS2's own picture in the recording shows their streaks: a line that is
there for one frame and starts at the shooter's gun. This turns a line about the gun in every picture and keeps the angles that got brighter.
From the CS2 to Blender proof (its streaks.py); here Blender itself reads the pictures, so nothing else is needed."""
import json,glob,math,os,tempfile,numpy as np
def project(c,p):
    V=np.array(c['view']).reshape(4,4); P=np.array(c['projection']).reshape(4,4); q=V@[*p,1]; 
    if q[2]>-1: return None
    return 640*(1+P[0,0]*q[0]/-q[2]),360*(1-P[1,1]*q[1]/-q[2])
class Pictures:
    """The recording's film at 1280x720, each picture's brightest channel, 0 to 255. Read as they are asked for: only a few are."""
    def __init__(s,film):
        import bpy
        s.bpy,s.got,s.scene=bpy,{},bpy.data.scenes.new('Streaks'); r=s.scene.render; r.resolution_x,r.resolution_y,r.resolution_percentage=1280,720,100; r.image_settings.file_format='PNG'; r.image_settings.color_mode='RGB'; r.image_settings.compression=0
        s.scene.view_settings.view_transform='Standard'; s.scene.view_settings.look='None'; s.scene.sequencer_colorspace_settings.name='sRGB'
        e=s.scene.sequence_editor_create(); m=e.strips.new_movie('film',film,1,1,fit_method='STRETCH'); m.transform.filter='BOX'; s.count=m.frame_duration; s.file=os.path.join(tempfile.mkdtemp(prefix='sightline-streaks-'),'p.png')
    def __len__(s): return s.count
    def __getitem__(s,k):
        if k not in s.got:
            s.scene.render.filepath=s.file.replace('p.png','p#'); s.scene.frame_start=s.scene.frame_end=k+1; s.bpy.ops.render.render(animation=True,scene=s.scene.name); os.replace(s.file.replace('p.png',f'p{k+1}.png'),s.file); i=s.bpy.data.images.load(s.file,check_existing=False); a=np.empty(1280*720*4,'f'); i.pixels.foreach_get(a); s.bpy.data.images.remove(i); s.got[k]=a.reshape(720,1280,4)[::-1,:,:3].max(2)*255
        return s.got[k]
    def close(s): s.bpy.data.scenes.remove(s.scene); os.path.exists(s.file) and os.remove(s.file); os.rmdir(os.path.dirname(s.file))
def soft(a):
    """A light 3x3 blur."""
    for x in(0,1): p=np.pad(a,[(1,1) if i==x else (0,0) for i in(0,1)],'reflect'); a=(p[:-2]+2*p[1:-1]+p[2:])/4 if x==0 else (p[:,:-2]+2*p[:,1:-1]+p[:,2:])/4
    return a
A=np.radians(np.arange(0,360,.5)); r=np.arange(40,700,2.)
def turn(G,k,x,y):
    """Every angle's score for a line from (x,y) in picture k: how much of it is brighter than both sides and than the pictures before and after."""
    D=np.clip(soft(G[k]-np.maximum(G[k-1],G[k+1])),0,60); u,v=np.cos(A)[:,None],-np.sin(A)[:,None]
    def at(s): return D[np.clip(y+r*v+s*u,0,719).astype(int),np.clip(x+r*u-s*v,0,1279).astype(int)]
    X,Y=x+r*u,y+r*v; w=(X>8)&(X<1272)&(Y>8)&(Y<712); e=np.minimum(at(0)-at(7),at(0)-at(-7)); on=(e>3)&w; n=np.maximum(w.sum(1),60); return on.sum(1)/n,np.where(on,e,0).sum(1)/n
def axes(angles):
    a,y=[math.radians(x) for x in angles[:2]]; d=np.array([math.cos(a)*math.cos(y),math.cos(a)*math.sin(y),-math.sin(a)]); s=np.cross(d,[0,0,1]); s/=np.linalg.norm(s); return d,s,np.cross(s,d)
def heading(c,o,d):
    """The direction in the picture (degrees, up is positive) in which a line from o along d leaves o, and how near it passes the eye."""
    V=np.array(c['view']).reshape(4,4)[:3]; q=V@[*o,1]; e=V[:,:3]@d; P=np.array(c['projection']).reshape(4,4); sx,sy=640*P[0,0],360*P[1,1]
    p=(q[0]/-q[2],q[1]/-q[2]); z=(-16-q[2])/e[2] if e[2]>1e-6 else 1e4; n=q+e*z; m=(n[0]/-n[2],n[1]/-n[2]); return math.degrees(math.atan2((m[1]-p[1])*sy,(m[0]-p[0])*sx))%360,np.linalg.norm(q-e*(q@e))
def usual(seen):
    """One clip has one delay. A streak in front of something bright can be found a picture early or late, so all get the most common one."""
    L=[b['late'] for b in seen]
    if len(L)<3: return
    k=max(sorted(set(L)),key=L.count)
    if L.count(k)*2>len(L):
        for b in seen:
            if b['late']!=k: print('streak: bullet at',b['packet_tick'],'was found',b['late'],'ticks late, the clip\'s others',k); b['late']=k
def find(take,bullets,ahead=0,ticks=(1,2,3),least=7.):
    """Give every bullet of another player whose streak the recording shows a 'miss': (radians off its aim, around it), so that its line runs the same
    way in the picture, and how many ticks 'late' it showed. `ahead`: how far the recording's frames are named ahead of what they show (clock.py). 'miss' is None where the shooter was in view but no streak was. Returns how many."""
    F=json.load(open(os.path.join(take,'camera.json')))['frames']; film=glob.glob(os.path.join(take,'beauty','*.mp4')); n=0
    for f in F: f['tick']-=ahead
    if not film or not any(math.dist(f['origin'],b['origin'])>=40 for b in bullets for f in F if f['tick']-b['packet_tick'] in ticks): return 0   # nobody else shot
    G=Pictures(film[0])
    for b in bullets:
        b.pop('miss',None); b.pop('late',None); best=(0,); looked=False; o=np.array(b['origin'])-[0,0,6.]
        for k in range(1,min(len(F),len(G))-1):
            if F[k]['tick']-b['packet_tick'] not in ticks or math.dist(F[k]['origin'],b['origin'])<40: continue
            p=project(F[k],o)
            if not p or not(0<p[0]<1280 and 0<p[1]<720): continue
            looked=True; on,s=turn(G,k,*p); S=on*s; j=int(S.argmax()); clear=S[j]/(np.partition(S,-12)[-12]+.3); best=max(best,(float(S[j]),k,j/2,float(clear)))
        if looked: b['miss']=None   # the shooter was in view and no streak was: none is drawn
        if best[0]<least or best[3]<1.6: continue
        k,want=best[1:3]; d,s,u=axes(b['angles']); reach=max(b.get('spread',.01),.004); T=[]
        for m in np.linspace(.05,3,60)*reach:
            for w in np.arange(0,360,2.): 
                v=d+s*m*math.cos(math.radians(w))+u*m*math.sin(math.radians(w)); v/=np.linalg.norm(v); h,near=heading(F[k],o,v); off=abs((h-want+180)%360-180)
                if near>6 and v@(np.array(F[k]['origin'])-o)>0: T.append((max(off-1,0)*3+abs(m/reach-.6),off,m,math.radians(w),near))
        if not T: continue
        t=min(T); 
        if t[1]>4 or t[2]>2*reach: continue
        b['miss']=[round(t[2],5),round(t[3],3)]; b['late']=F[k]['tick']-b['packet_tick']; n+=1; print('streak: bullet at',b['packet_tick'],'picture',k,'tick +%d'%(F[k]['tick']-b['packet_tick']),'angle',want,'score %.1f clear %.1f'%(best[0],best[3]),'miss %.2f of its spread, passes %.0f units away'%(t[2]/reach,t[4]))
    usual([b for b in bullets if b.get('late') is not None]); G.close(); return n
