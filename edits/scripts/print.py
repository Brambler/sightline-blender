import os,sys,cv2,json,numpy as np,time,math
import zf,exr,layers,raster
from pathlib import Path
from math import sin,cos
cv2.setNumThreads(2); W,H=1920,1080;CAM=json.load(open('camera.json'))['frames'];HIT=np.array(json.load(open('hit.json'))['chest']);DOOR=np.array([605.,-1786.,-347.]);Y,X=np.mgrid[:H,:W].astype('f4');K=np.ones((3,3),'u1');rng=np.random.default_rng(11)
def cam(f):
 c=CAM[f];return raster.cam(np.array([0,*c['pos'],c['fov'],c['roll'],c['pitch'],c['yaw']]),W,H)
def project(V,P):
 e,R,fo=V;v=(P-e)@R.T;return v[...,0]*fo/np.maximum(.01,v[...,2])+960,v[...,1]*fo/np.maximum(.01,v[...,2])+540,v[...,2]
def ss(v,a,b):
 t=np.clip((v-a)/(b-a),0,1);return t*t*(3-2*t)
def mix(a,b,f):return a+(b-a)*f[...,None]
def c(h):return np.float32(list(bytes.fromhex(h)))
ink=c('112337');paper=c('FFEAC4');gold=c('FFB739');red=c('ED3220');foam=c('FFF2CE')
def noise(w,h):return cv2.resize(rng.normal(size=(h,w)).astype('f4'),(W,H),interpolation=cv2.INTER_CUBIC)
fiber=noise(220,720)*2.2+noise(45,255)*1.6+noise(14,32)*2+noise(W,H)*3.9+noise(4,3)*2;warp=noise(12,7)*23+noise(60,34)*7+noise(240,135)*2
# Cylindrical sky. Layered ink washes, a flat sun, snow-cut ridges and ribbons of mist.
def landscape():
 x=np.linspace(-114,169,7500,dtype='f4')[None,:];y=np.linspace(57,-12,1700,dtype='f4')[:,None];a=np.broadcast_to(mix(c('FFE3A0'),c('1682A0'),ss(y,6,33)),(1700,7500,3)).copy();
 sun=((x+36)**2+(y-20)**2);a[sun<11.2**2]=c('F34120');a[(sun>11.55**2)&(sun<11.72**2)]=foam
 for j in range(3):
  raw=0
  for w in (32,72,190,365,960,2700):raw=raw+cv2.resize(rng.normal(size=(1,w)).astype('f4'),(7500,1),interpolation=cv2.INTER_CUBIC)*(36/w)**.53
  ridge=10-3*j+raw*2.2;pk=np.maximum(23-abs(x+57)*.73,21-abs(x-24)*.85)+raw*.55
  if j==0:ridge=np.maximum(ridge,pk)
  a[y<ridge]=[c('659BA0'),c('33748C'),c('194661')][j]
  if j==0:
   snow=(y<ridge)&(y>14+raw*1.55+1.2*np.sin(x*3+y*.95));a[snow]=foam
 for i in range(78):
  u=rng.uniform(-92,133);v=rng.uniform(6,32);sz=rng.uniform(1.2,10);h=rng.uniform(.06,.42);rect=(abs(y-v)<h)&(abs(x-u)<sz);a[rect]=a[rect]*.18+foam*.82
  if i%2: a[(abs(y-v-h*1.8)<h*.76)&(abs(x-u+sz*.36)<sz*.38)]=foam
 return np.uint8(a)
if not os.path.exists('sky.png'):cv2.imwrite('sky.png',landscape())
sky=cv2.imread('sky.png');LUT=np.float32([np.maximum(0,v/4095)**.45*255 for v in range(4096)])
def sample(a):return LUT[np.uint16(np.clip(a*4095,0,4095))]
def matte(name,f):
 a=cv2.imread(f'mattes/{name}{f}.png',-1);assert a is not None;return a
def palette(colors,levels):return np.uint8(np.stack([np.interp(np.arange(256),levels,[c(h)[i] for h in colors]) for i in range(3)],axis=1))
gun=palette(['071325','122337','163E57','247A89','DB4A24','F2A737','FFE3A2','FFFADE'],[0,39,63,96,114,145,172,230]);person=palette(['040D1D','071934','18384F','B62D1A','FFB733','FFF5D9'],[0,70,117,141,164,218])
def print_layer(image,layer,pal,who=False):
 box=cv2.boundingRect(layer[:,:,3].copy())
 if not box[2]:return
 a,b,w,h=box;q=np.s_[max(0,b-5):b+h+5,max(0,a-5):a+w+5];p=layer[q];al=p[:,:,3].astype('f4')/255;gray=np.uint8(np.minimum(cv2.cvtColor(p,cv2.COLOR_RGBA2GRAY)/np.maximum(al,.01),255));z=pal[gray].astype('f4');diff=cv2.morphologyEx(gray,cv2.MORPH_GRADIENT,K);z=mix(z,ink,ss(diff,30,85)*(.48 if who else .72));dest=image[q];
 if who:dest[:]=mix(dest,foam,cv2.dilate(al,K,iterations=2)*.99)
 dest[:]=mix(dest,ink,cv2.dilate(al,K));dest[:]=mix(dest,z,al)
def rim(v,k):return np.abs((v+.5*k)%k-.5*k)
def gate(a,Z,e,d,f):
 dx,dy,dz=d;dep=(-1786-e[1])/np.maximum(dy,.00001);x=e[0]+dep*dx;z=e[2]+dep*dz;m=(dep<Z+1)&(x>471)&(x<863)&(z>-417)&(z<-221)
 if not m.any():return np.zeros_like(m)
 u=x[m]-605;v=z[m]+347;r=np.hypot(u,v);ang=np.arctan2(v,u);rr=r+np.sin(ang*11+r*.14)*1.35+np.sin(ang*39)*.85
 wall=np.full((len(r),3),c('F5C170'));wall[(rim(u,22)<1.1)|(rim(v,32)<1.15)]=c('92271A');wall[(rim(u,88)<2)|(rim(v,96)<2)]=ink
 wall[r<115]=ink;wall[r<111]=gold;wall[r<106]=c('0F3950');wall[(r<101)&(rim(r,8)<.39)]=c('326379');wall[(r<101)&(abs(np.sin(ang*12))<.025)]=c('508283');wall[r<49]=red;wall[r<44]=c('F04C20');wall[(r<49)&(r>47)]=foam
 # A folded crane crest on the two shoji screens.
 def tri(p0,p1,p2,h):
  def side(a,b):return (u-a[0])*(b[1]-a[1])-(v-a[1])*(b[0]-a[0])
  a0=side(p0,p1);a1=side(p1,p2);a2=side(p2,p0);wall[((a0>=0)&(a1>=0)&(a2>=0))|((a0<=0)&(a1<=0)&(a2<=0))]=h
 tri((-9,-4),(-36,18),(4,0),paper);tri((-9,-4),(10,-11),(29,29),foam);tri((-9,-4),(10,-11),(1,1),gold);tri((6,-9),(29,2),(25,7),paper);tri((25,7),(34,3),(27,3),gold)
 if f>=373:
  edge=12+102*(1-np.exp(-(f-373)*.34));hole=rr<edge;wall[hole]=mix(a[m][hole],gold,.16*np.ones(hole.sum(),'f4'));wall[abs(rr-edge)<2.8]=gold;wall[abs(rr-edge)<1.15]=foam
 a[m]=wall;Z[m]=np.where(rr<=edge, Z[m],dep[m]) if f>=373 else dep[m];return m
# Real three-dimensional petals: tumble with a steady wind, then ride the ink burst.
def cloud(n):return rng.random((n,8))
pet=cloud(440);burst=cloud(390);flecks=cloud(130)
def blossoms(a,Z,V,f):
 t=f/60;P=np.column_stack([pet[:,0]*1740-260+72*t,pet[:,1]*2210-3380+38*t,((pet[:,2]*680-55*t)%680)-414]);P[:,1]+=np.sin(pet[:,3]*6+2*t)*22;P[:,2]+=np.sin(pet[:,4]*6+3*t)*14
 sets=[(P,pet,.83)]
 if f>=191:
  u=(f-191)/60;v=(1-np.exp(-u*1.7));ph=burst[:,0]*6.28;d=burst[:,1]**.7;P=HIT+np.column_stack([-burst[:,2]*1370*v,800*v*np.cos(ph)*d+380*v,530*v*np.sin(ph)*d+210*v-100*u*u]);sets.append((P,burst,1.32))
 for P,rand,s in sets:
  x,y,z=project(V,P);sz=np.clip((rand[:,4]*5+2)*V[2]/np.maximum(10,z)*s,1.2,35);rot=rand[:,6]*180+t*rand[:,7]*290
  ok=(z>48)&(x>-30)&(x<1950)&(y>-30)&(y<1110)&(z<Z[np.clip(y.astype(int),0,1079),np.clip(x.astype(int),0,1919)]+3)
  for i in np.where(ok)[0]:
   if abs(x[i]-960)<56 and abs(y[i]-553)<78:continue
   h=sz[i];w=h*(.16+.48*abs(sin(t*5+rand[i,5]*9)));col=[(243,54,29),(255,223,160),(255,145,122),(255,243,205)][int(rand[i,3]*4)];theta=math.radians(rot[i]);dx=cos(theta);dy=sin(theta);pts=np.float32([[-1,0],[-.6,-.75],[.26,-1],[1,-.58],[.72,0],[1,.55],[.35,1],[-.58,.63]])@np.float32([[h*dx,h*dy],[-w*dy,w*dx]])+[x[i],y[i]];cv2.fillPoly(a,[np.int32(pts*4)],col,shift=2)
   if h>5:cv2.line(a,tuple(np.int32(pts[0])),tuple(np.int32(pts[4])),(177,45,23),1)
def inkwave(a,V,f):
 P=HIT if f<373 else DOOR;x,y,z=project(V,P);t=f-(191 if f<373 else 373)
 gray=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY);bw=mix(ink,paper,ss(gray,12,243));bw+=np.sin(Y*.095+warp*.04)[...,None]*1.45
 if t<0:
  # The sun and vermilion lamps are the only inks loaded at first.
  warm=ss(a[...,0]-a[...,1],98,154)*ss(a[...,0],185,238);return mix(bw,a,warm*np.float32(.89*(1-ss(f,157,184))))
 if t<56 and f<373:
  u=X-x;v=Y-y;d=cv2.magnitude(u.astype('f4'),v.astype('f4'));w=cv2.phase(u.astype('f4'),v.astype('f4'));r=12+t*17+.18*t*t;smear=np.sin(w*7+1.7)*.046+np.sin(w*23)*.017+np.sin(w*69)*.009;D=d*(1+smear)+warp*.93*min(t*.24,1);m=ss(r-D,-5,10);a=mix(bw,a,m);a=mix(a,red,(1-ss(abs(r-D),4,23))*.86);a=mix(a,ink,(1-ss(abs(r-D+22),1,7))*.9);a=mix(a,gold,(1-ss(abs(r-D-15),1.2,4))*.9)
  for i in range(len(flecks)):
   j,s,b= flecks[i,:3];dr=r*(1.03+.5*b);xx=int(x+dr*cos(j*6.28));yy=int(y+dr*sin(j*6.28));cv2.ellipse(a,(xx,yy),(round(s*s*13)+1,round(4*s)+1),j*360,0,360,[(195,35,19),(15,34,44),(255,189,68)][i%3],-1)
 if t<14:
  for i,vals in enumerate(flecks[:64]):
   ph=vals[0]*6.283;le=(.3+vals[1])*(64+17*t);st=12+t*19;wid=(1-t/14)*vals[2]**3*.058;pts=np.int32([[x+q*cos(p),y+q*sin(p)] for q,p in ((st,ph),(le+st,ph+wid*.4),(st+le*.16,ph+wid))]);cv2.fillConvexPoly(a,pts,[(251,171,43),(255,245,198),(197,28,12)][i%3])
 return a
def draw(f):
 V=cam(f);e,R,fo=V;e=e.astype('f4');R=R.astype('f4');fo=np.float32(fo);dx,dy,dz=[(X-959.5)*(R[0,j]/fo)+(Y-539.5)*(R[1,j]/fo)+R[2,j] for j in range(3)]
 pl=zf.load('block/%05d.z'%f);Z=pl[:,:,4].copy();Z[pl[:,:,3]<.5]=60000;bg=sample(pl[:,:,:3]); az=cv2.phase(dx,dy,angleInDegrees=True);az[az>200]-=360;el=cv2.phase(cv2.magnitude(dx,dy),dz,angleInDegrees=True);el[el>180]-=360;wash=cv2.remap(sky,(az+114)*(7499/283),(57-el)*(1699/69),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE);a=bg+wash*(1-pl[:,:,3:4]);a=np.minimum(a,255)
 # Print overlapping scallops on the blue containers, registered in world space.
 mask=(a[:,:,2]>a[:,:,0]*1.8)&(a[:,:,1]>49)&(a[:,:,0]<65)&(Z<1700)&(Z>55)
 if mask.any():
  u=(e[0]+e[1]+(dx[mask]+dy[mask])*Z[mask]);v=e[2]+dz[mask]*Z[mask];r0=np.hypot(rim(u,24),v%16);r1=np.hypot(rim(u+12,24),(v+8)%16);r=np.where(v%16<8,np.where(r0<12,r0,r1),np.where(r1<12,r1,r0));a[mask]+=((1-ss(rim(r,3),.1,.48))*(r<=12))[:,None]*c('256062')*.46
 # Engrave contours in dark indigo, with faint wood grain cutting through the shaded areas.
 lum=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY);edge=cv2.morphologyEx(cv2.GaussianBlur(lum,(3,3),.6),cv2.MORPH_GRADIENT,K);a=mix(a,ink,ss(edge,14,72)*.86);a=mix(a,ink,ss((Y+X*.3+warp*.02)%6,4.6,5.7)*(1-ss(lum,50,137))*.19)
 if f>220:gate(a,Z,e,(dx,dy,dz),f)
 blossoms(a,Z,V,f);a=inkwave(a,V,f) if f<247 or 373<=f<387 else a
 p=matte('players',f)
 if f>=373:
  op=matte('playersOpen',f);dep=cv2.erode(exr.read(f'{layers.T}/depthPlayers/{f:05d}.exr')[1][:,0],K);m=(dep<Z+3)&(dep<900)&(op[:,:,3]>0);px=e[0]+(-1786-e[1])*dx/np.maximum(.001,dy);pz=e[2]+(-1786-e[1])*dz/np.maximum(.001,dy);m&=(px>476)&(px<859)&(pz>-417)&(pz<-224);p[m]=op[m]
 print_layer(a,p,person,True);print_layer(a,matte('viewModel',f),gun)
 b=matte('particlesBlack',f).astype('f4');w=matte('particlesWhite',f).astype('f4');tr=np.clip(np.min(w-b,2)/254,0,1);a=a*(.12+.88*tr[:,:,None])+b*c('FFDA8E')/255
 if f<191:
  a=mix(a,ink,.08*(1-ss(cv2.cvtColor(a,cv2.COLOR_RGB2GRAY),0,180)))
 a+=fiber[:,:,None]*(.58+.4*ss(a[:,:,1],0,138)[:,:,None]);a=a*.966+np.float32([5,3,1]);out=np.uint8(np.clip(a,0,255));return out[:,:,::-1]
if __name__=='__main__':
 od=Path(sys.argv[1]);od.mkdir(exist_ok=True);start=time.time()
 for q in sys.argv[2:]:
  i,_,j=q.partition('-')
  for f in range(int(i),int(j or i)+1):
   out=od/('%05d.png'%f)
   if out.exists() and j:continue
   t=time.time();a=draw(f);assert cv2.imwrite(str(out),a,[cv2.IMWRITE_PNG_COMPRESSION,1]);print(f,round(time.time()-t,2),round(time.time()-start),flush=True)
