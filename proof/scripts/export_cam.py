"""Camera file for Blender: one row per recorded frame, in Source units and degrees (the shape Sightline would export)."""
import sys,os,json; sys.path.insert(0,'scripts'); import receipts,numpy as np
T=open('take.txt').read().strip(); sh=os.path.dirname(os.path.dirname(T)); v=receipts.load(sh+'/receipt_view.campath.xml'); c=receipts.load(sh+'/receipt_clock.campath.xml')
d=np.load('cmp/demo_view.npy'); row=lambda r,k:dict(tick=round(c[k,0]*64,3),pos=[round(x,5) for x in r[1:4]],pitch=round(r[6],6),yaw=round(r[7],6),roll=round(r[5],6),fov=r[4])
json.dump(dict(format='sightline-camera',version=0,map='de_nuke',units='source',fps=60,tick_rate=64,width=1920,height=1080,fov_is='horizontal at 4:3',frames=[row(r,k) for k,r in enumerate(v)]),open('camera.json','w'))
json.dump(dict(frames=[row(r,k) for k,r in enumerate(d)]),open('camera_demo.json','w'))
