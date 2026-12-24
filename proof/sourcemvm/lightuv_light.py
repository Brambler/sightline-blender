"""For places that moved between two lightuv.py files: how different is the baked light there? <scene.blend> <old.json> <new.json>"""
import bpy,sys,json,math
import numpy as np
f,a,b=sys.argv[sys.argv.index('--')+1:][:3]; bpy.ops.wm.open_mainfile(filepath=f,load_ui=False); a,b=json.load(open(a)),json.load(open(b))
use=[g for g in bpy.data.node_groups if 'irradiance' in g.name.lower() or 'baked' in g.name.lower()]; I={n.image for g in use for n in g.nodes if n.type=='TEX_IMAGE' and n.image}
print('INFO groups',len(use),'atlases',[(tuple(i.size),i.users) for i in I]); im=max(I,key=lambda i:i.size[0]*i.size[1]); w,h=im.size; px=np.empty(w*h*4,np.float32); im.pixels.foreach_get(px); px=px.reshape(h,w,4)[...,:3]
def L(u): x=min(w-1,max(0,int(u[0]*w))); y=min(h-1,max(0,int(u[1]*h))); return px[max(0,y-1):y+2,max(0,x-1):x+2].mean((0,1))
for k in('faces','props'):
    P=[(x,y,n) for n in a[k].keys()&b[k].keys() for x,y in (zip(a[k][n],b[k][n]) if k=='faces' else [(a[k][n],b[k][n])]) if x and y and math.dist(x,y)>=2e-4]
    d=np.array([math.dist(x[:2],y[:2])*w for x,y,_ in P]); r=np.array([(L(y).mean()+1e-3)/(L(x).mean()+1e-3) for x,y,_ in P]); s=np.abs(np.log2(r))
    print('INFO',k,len(P),'moved, pixels in the atlas: median %.1f, 90%% %.1f'%(np.median(d),np.percentile(d,90)),'| light change in stops: median %.2f 90%% %.2f max %.2f'%(np.median(s),np.percentile(s,90),s.max()),'| over half a stop',int((s>.5).sum()),'brighter',int((r>1.41).sum()),'darker',int((r<.707).sum()),'in',len({n for (x,y,n),q in zip(P,s) if q>.5}),'objects')
