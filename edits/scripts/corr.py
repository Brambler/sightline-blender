import sys; sys.path.insert(0,'scripts'); import layers,raster,json,numpy as np,cv2
CAM=json.load(open('camera.json'))['frames']; W,H=1920,1080; out={}
for f in (373,376,379,382,385,388,391,394,397,400,405,410,420,430,450,470,489):
    c=CAM[f]; e,R,fo=raster.cam(np.array([0,*c['pos'],c['fov'],c['roll'],c['pitch'],c['yaw']],float),W,H)
    def pr(P): v=R@(np.array(P)-e); return W/2+fo*v[0]/v[2],H/2+fo*v[1]/v[2],v[2]
    a=layers.one('playersOpen',f)[...,3]; n,lab,st,ce=cv2.connectedComponentsWithStats((a>.5).astype('u1')); hx,hy,_=pr((640,-1690,-385))
    cand=[(abs(ce[i][0]-hx),i) for i in range(1,n) if st[i][4]>60 and abs(ce[i][1]-hy)<90]; i=min(cand)[1]; x,y,w,h=st[i][:4]
    def wall(px,py): d=np.array([(px-W/2)/fo,(py-H/2)/fo,1])@R; t=(-1784-e[1])/d[1]; return e+t*d
    p,q=wall(x,y+h),wall(x+w,y); print(f,'eye',e.round(),'box',x,y,w,h,'wall x %.0f..%.0f z %.0f..%.0f'%(p[0],q[0],p[2],q[2])); out[f]=[int(x),int(y),int(w),int(h)]
json.dump(out,open('vic2.json','w'))
