"""layer_sheet.py out.jpg x y w h scale f0 f1 step : crops of main, world, players, playersOpen(on grey), particles, by frame"""
import sys,numpy as np,cv2; sys.path.insert(0,'scripts'); import layers
o=sys.argv[1]; x,y,w,h=map(int,sys.argv[2:6]); sc=float(sys.argv[6]); a,b,st=map(int,sys.argv[7:10]); F=range(a,b,st); cols=[]
want=sys.argv[10].split(',') if len(sys.argv)>10 else ['main','players','playersOpen','particlesBlack']
G={k:layers.frames(k,a,b-a) for k in want}
for f in range(a,b):
    L={k:next(g) for k,g in G.items()}
    if f not in F: continue
    c=[]
    for k in want:
        q=L[k][y:y+h,x:x+w]
        if q.shape[2]==4: q=q[...,:3]+np.array([.15,.35,.15])*(1-q[...,3:])
        q=(np.clip(q,0,1)[...,::-1]*255).astype('u1'); q=cv2.resize(q,None,fx=sc,fy=sc,interpolation=cv2.INTER_AREA if sc<1 else cv2.INTER_CUBIC); 
        if k==want[0]: q=q.copy(); cv2.putText(q,str(f),(5,20),0,.6,(0,255,255),2)
        c.append(q)
    cols.append(np.vstack(c))
cv2.imwrite(o,np.hstack(cols),[1,88])
