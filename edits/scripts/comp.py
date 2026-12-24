"""comp.py <space|toy> <renderdir> <outdir> <first> <last> [frame,frame,..]: put CS2's gun, players and particles over the Blender frames, with the effects."""
import sys,os,json,numpy as np,cv2; sys.path.insert(0,'scripts'); import layers,exr,zf,raster
cv2.setNumThreads(2); MODE,RD,OD,A,Z1=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),int(sys.argv[5]); ONLY=set(map(int,sys.argv[6].split(','))) if len(sys.argv)>6 else None
os.makedirs(OD,exist_ok=True); CAM=json.load(open('camera.json'))['frames']; HIT=json.load(open('hit.json')); FALL=dict((k,np.array(p)) for k,p in json.load(open('fall.json'))); K1,K2=191,373; W,H=1920,1080
HOLE=np.array([605.,-1786.,-347.]); C=lambda h:np.array([((int(h[i:i+2],16)/255+.055)/1.055)**2.4 for i in(0,2,4)],'f4'); ss=lambda x,a,b:(lambda t:t*t*(3-2*t))(np.clip((x-a)/(b-a),0,1))
def view(f): c=CAM[f]; return raster.cam(np.array([0,*c['pos'],c['fov'],c['roll'],c['pitch'],c['yaw']],float),W,H)
def proj(V,P): e,R,fo=V; v=(np.atleast_2d(P)-e)@R.T; z=np.maximum(v[:,2],1e-3); return W/2+fo*v[:,0]/z,H/2+fo*v[:,1]/z,v[:,2]
yy,xx=np.mgrid[:H,:W].astype('f4')
def rays(V): e,R,fo=V; d=np.stack([(xx+.5-W/2)/fo,(yy+.5-H/2)/fo,np.ones_like(xx)],-1); return d@R.astype('f4')   # world direction, unit along the view axis
def splat(img,x,y,c):
    """add colours c at sub-pixel points"""
    x0=np.floor(x-.5).astype(int); y0=np.floor(y-.5).astype(int); fx=x-.5-x0; fy=y-.5-y0
    for a in(0,1):
        for b in(0,1):
            X=x0+a; Y=y0+b; m=(X>=0)&(X<W)&(Y>=0)&(Y<H); w=(fx if a else 1-fx)*(fy if b else 1-fy); np.add.at(img,(Y[m],X[m]),(c*w[:,None])[m])
def zat(Z,x,y): return Z[np.clip(y.astype(int),0,H-1),np.clip(x.astype(int),0,W-1)]
def bloom(x,k=.16,thr=.85):
    b=np.maximum(x-thr,0); b=np.minimum(b,40); s=cv2.resize(b,(W//2,H//2),interpolation=cv2.INTER_AREA); o=0
    for i,g in enumerate((2,5,12,28,60)): q=cv2.resize(s,(W>>(i//2+1),H>>(i//2+1)),interpolation=cv2.INTER_AREA); q=cv2.GaussianBlur(q,(0,0),g/(1<<(i//2))); o=o+cv2.resize(q,(W,H),interpolation=cv2.INTER_LINEAR)*(1.,.8,.7,.55,.45)[i]
    return x+o*k
def tone(x,s=.72): x=np.maximum(x,0); return np.where(x<s,x,s+(1-s)*(1-np.exp(-(x-s)/(1-s)/1.6)))
rng=np.random.default_rng(3)
# ---- star field
D=rng.normal(size=(26000,3)); D/=np.linalg.norm(D,axis=1,keepdims=True); mag=rng.pareto(1.55,len(D)); mag=np.minimum(.05+.09*mag,5.); tint=np.array([C('FFFFFF'),C('BFD4FF'),C('FFE0B8'),C('FFC4D8')])[rng.integers(0,4,len(D))]; tw=rng.uniform(0,6.28,len(D))
# ---- soft noise puffs
def mkpuff(i):
    r=np.random.default_rng(100+i); n=0
    for o in range(5): n=n+cv2.resize(r.random((4<<o,4<<o)).astype('f4'),(192,192),interpolation=cv2.INTER_CUBIC)*.55**o
    n=(n-n.min())/(n.max()-n.min()); g=np.linspace(-1,1,192); d=np.hypot(*np.meshgrid(g,g)); return (ss(1-d-(.55-n*.75),0,.5)*(.45+.75*n)).astype('f4')
PUFF=[mkpuff(i) for i in range(14)]
def puff(img,trans,Zs,V,p,size,col,op,rot,k,soft=60.):
    """emissive puff with some opacity, depth tested softly"""
    x,y,z=proj(V,p); 
    if z[0]<20: return
    r=V[2]*size/z[0]; x,y=float(x[0]),float(y[0])
    if r<1.5 or x+r<0 or x-r>W or y+r<0 or y-r>H: return
    n=int(np.ceil(2*r)); x0=int(x-r); y0=int(y-r); M=cv2.getRotationMatrix2D((95.5,95.5),rot,1.); s=cv2.resize(cv2.warpAffine(PUFF[k%14],M,(192,192)),(n,n),interpolation=cv2.INTER_AREA if n<192 else cv2.INTER_LINEAR)
    a0,b0=max(x0,0),max(y0,0); a1,b1=min(x0+n,W),min(y0+n,H)
    if a1<=a0 or b1<=b0: return
    s=s[b0-y0:b1-y0,a0-x0:a1-x0]*np.clip((Zs[b0:b1,a0:a1]-z[0])/soft+.6,0,1); q=slice(b0,b1),slice(a0,a1); o=np.clip(s*op,0,.95)[...,None]
    img[q]=img[q]*(1-o)+s[...,None]*col; trans[q]*=1-o
def flare(img,x,y,I,L,col,ang=0.):
    """long thin diffraction spikes: what makes it read as a star"""
    for i,(l,k) in enumerate(((1,1),(1,1),(.5,.55),(.5,.55))):
        a=ang+i*np.pi/2 if i<2 else ang+np.pi/4+(i-2)*np.pi/2; n=int(L*l*2); t=np.linspace(-1,1,max(n,2)); splat(img,x+t*L*l*np.cos(a),y+t*L*l*np.sin(a),(I*k*(1-abs(t))**3)[:,None]*col)
def glow(img,x,y,r,I,col): img+= (I/(1+((xx-x)**2+(yy-y)**2)/r**2)**1.5)[...,None]*col
def heat(t):
    """white, yellow, orange, magenta, violet as it cools (t 0..1)"""
    k=np.array([0,.14,.32,.55,.8,1.]); c=np.array([[9,8.2,7.4],[7,4.2,1.4],[4.2,1.35,.25],[1.9,.30,.42],[.55,.12,.6],[.05,.02,.12]],'f4'); return np.stack([np.interp(t,k,c[:,i]) for i in range(3)],-1)
# ---- the star's blast
n=190; bd=rng.normal(size=(n,3)); bd[:,2]=abs(bd[:,2])*1.05+.05; bd/=np.linalg.norm(bd,axis=1,keepdims=True); br=rng.uniform(.15,1,n)**.7; bs=rng.uniform(.7,1.3,n); blag=rng.uniform(0,.07,n); brot=rng.uniform(0,360,n); bsp=rng.uniform(-40,40,n)
def sparks(m,seed,v0,v1,up): r=np.random.default_rng(seed); d=r.normal(size=(m,3)); d[:,2]=abs(d[:,2])*up; d/=np.linalg.norm(d,axis=1,keepdims=True); return d*r.uniform(v0,v1,(m,1)),r.uniform(.45,2.1,m),r.uniform(.4,1.6,m)
SP=sparks(1500,8,150,1500,1.2); SP2=sparks(420,9,60,620,.6); SP2[0][:,1]=-abs(SP2[0][:,1])
def spark_layer(img,Zs,V,c0,S,t,g,drag,gain,ramp,floor=-414.):
    v,life,b=S; lin=np.zeros((H,W,3),'f4'); m=t<life
    for j in range(7):
        u=max(t-j*.0045,0); k=(1-np.exp(-drag*u))/drag; p=c0+v*k; p[:,2]-=.5*g*u*u; p[:,2]=np.maximum(p[:,2],floor); x,y,z=proj(V,p); ok=m&(z>25)&(z<zat(Zs,x,y)+12); a=np.maximum(1-t/life,0)**1.3*b*gain*(1-j/8)*np.clip(700/np.maximum(z,1),.5,2.2); splat(lin,x[ok],y[ok],(ramp(np.clip(t/life,0,1))*a[:,None])[ok].astype('f4'))
    img+=cv2.GaussianBlur(lin,(0,0),.75)*2.4
def space_fx(img,Zs,V,f):
    trans=np.ones((H,W,1),'f4'); e,R,fo=V
    if f in FALL and f<K1:
        P=np.array([FALL.get(k,FALL[min(FALL)]) for k in range(max(min(FALL),f-26),f+1)]); q=np.linspace(0,len(P)-1,900) if len(P)>1 else np.zeros(1); i=np.floor(q).astype(int); fr=(q-i)[:,None]; T=P[i]*(1-fr)+P[np.minimum(i+1,len(P)-1)]*fr; x,y,z=proj(V,T); u=q/max(len(P)-1,1); ok=z<zat(Zs,x,y)
        for wd,c,g in((16,'6A4BFF',.8),(8,'58C8FF',1.2),(2.6,'FFF0D8',3.2)):
            l=np.zeros((H,W,3),'f4'); splat(l,x[ok],y[ok],(np.float32(C(c))*(g*u**2.2)[:,None]*wd*.8)[ok].astype('f4')); img+=cv2.GaussianBlur(l,(0,0),wd*(.6+1100/np.median(z)*.5))*2.2
        x,y,z=proj(V,P[-1]); x,y,z=float(x[0]),float(y[0]),float(z[0]); a=ss(f,min(FALL),min(FALL)+9); r=max(4.2,fo*26/z); glow(img,x,y,r,26*a,np.float32([1,.93,.8])); glow(img,x,y,r*7,.35*a,C('8FB8FF')); flare(img,x,y,12*a,110+190000/z,np.float32([1,.95,.88]),.08)
    if f>=K1:
        t=(f-K1)/60; c0=np.array(HIT['chest']); x,y,z=(float(q[0]) for q in proj(V,c0)); 
        d=rays(V); P=e+d*Zs[...,None]; far=Zs<9000
        R0=1900*(1-np.exp(-1.7*t)); rr=np.linalg.norm(P-np.array(HIT['ground']),axis=-1); w=16+70*t; I=2.6*np.exp(-t/.38)
        if I>.02: s=np.exp(-((rr-R0)/w)**2)+.05*np.exp(-np.maximum(R0-rr,0)/(w*3))*(rr<R0); img+=(I*s*far)[...,None]*(C('8FE9FF')*np.exp(-t/.25)+C('B06BFF')*(1-np.exp(-t/.25)))
        if t<1.7:
            order=np.argsort(-((c0+bd)@R[2]))
            for i in order:
                u=t-blag[i]*.6
                if u<0: continue
                k=1-np.exp(-6.5*u); p=c0+bd[i]*br[i]*290*k*np.array([1,1,1.0])+np.array([0,0,60*u]); a=np.clip(u/(.75+.75*bs[i]*(1.15-br[i]*.5)),0,1)
                if a>=1: continue
                puff(img,trans,Zs,V,p,(22+100*k)*bs[i],heat(a*.95)*(1-a)**.8*.5,.62*(1-a)**.7,brot[i]+bsp[i]*u,i)
        spark_layer(img,Zs,V,c0,SP,t,150,1.5,2.6,lambda q:heat(.08+q*.62)*.42)
        if z>20:
            vis=1. if t<.12 else np.clip((zat(Zs,np.array([x]),np.array([y]))[0]-z)/60+1,.35,1)
            glow(img,x,y,fo*42/z+6,30*np.exp(-t/.05),np.float32([1,.92,.8])); glow(img,x,y,240,1.0*np.exp(-t/.09),C('FFB070')); glow(img,x,y,fo*120/z,1.1*np.exp(-t/.5)*vis,C('FF7A3A')); flare(img,x,y,34*np.exp(-t/.16),240+420*np.exp(-t/.12),np.float32([1,.9,.78]),.08)
    if f>=K2:
        t=(f-K2)/60; x,y,z=(float(q[0]) for q in proj(V,HOLE)); glow(img,x,y,16,16*np.exp(-t/.05),C('CFEAFF')); glow(img,x,y,120,.8*np.exp(-t/.12),C('5FA8FF')); flare(img,x,y,10*np.exp(-t/.09),190,C('BFE4FF'),.35)
        spark_layer(img,Zs,V,HOLE,SP2,t,150,3.,1.7,lambda q:(C('E8F6FF')*(1-q[:,None])**2*3+C('4F9BFF')*(1-q[:,None])*1.6+C('9A4BFF')*.5*q[:,None]))
    return img
def toy_fx(img,Zs,V,f):
    base=img.copy()
    trans=np.ones((H,W,1),'f4')
    if f>=K2:
        t=(f-K2)/60; c0=HOLE+np.array([25,0,0.]); x,y,z=(float(q[0]) for q in proj(V,HOLE)); glow(img,x,y,22,14*np.exp(-t/.04),C('FFF0C8')); glow(img,x,y,150,.7*np.exp(-t/.09),C('FFC870'))
        for i in np.argsort(-(DP[:,1]))[::-1]:
            u=t-DL[i]
            if u<0 or u>DT[i]: continue
            a=u/DT[i]; k=1-np.exp(-3.8*u); p=np.array([DP[i,0],DP[i,1],DP[i,2]])+DV[i]*k+np.array([0,0,16*u]); puff(img,trans,Zs,V,p,(9+44*k)*DS[i],DC*.55*(1-a)**1.4,.60*(1-a)**1.4,brot[i]+bsp[i]*u,i,40.)
        vx,vy,vz=proj(V,np.array([767.,-1690.,-378.])); m=np.exp(-(((xx-vx[0])/75)**2+((yy-vy[0])/62)**2)**1.5)*ss(t,.02,.10)*.85; img[:]=img*(1-m[...,None])+base*m[...,None]   # dust stays thin where the player behind the door is
    return img
dr=np.random.default_rng(21); nd=120; DP=np.stack([dr.uniform(490,860,nd),np.full(nd,-1796.),dr.uniform(-412,-232,nd)],1); q=DP-HOLE; DL=np.linalg.norm(q,axis=1)/2600; DV=np.stack([q[:,0]*.5+dr.uniform(-30,30,nd),dr.uniform(-150,-20,nd),dr.uniform(-10,70,nd)],1); DT=dr.uniform(.5,1.35,nd); DS=dr.uniform(.6,1.25,nd); DC=np.float32([.95,.90,.82])
def layer(l,grade):
    a=l[...,3:]; return grade(zf.lin(np.clip(l[...,:3]/np.maximum(a,1e-4),0,1)))*a,a
def lum(c): return (c@np.float32([.2126,.7152,.0722]))[...,None]
def done(p):
    if not os.path.exists(p): return False
    with open(p,'rb') as h: h.seek(0,2); n=h.tell(); h.seek(max(n-8,0)); return h.read()[:4]==b'IEND'
def main():
    neb=np.load('nebula.npy') if MODE=='space' else None; names=['players','playersOpen','viewModel','particlesBlack','particlesWhite']; G={k:layers.frames(k,A,Z1-A+1) for k in names}
    for f in range(A,Z1+1):
        L={k:next(g) for k,g in G.items()}
        if ONLY and f not in ONLY: continue
        if not ONLY and done(f'{OD}/{f:05d}.png'): continue
        a=zf.load(f'{RD}/{f:05d}.z'); Zb=a[...,4].copy(); Zb[a[...,3]<.5]=60000; V=view(f); e,R,fo=V; t1=(f-K1)/60; t2=(f-K2)/60
        if MODE=='space':
            d=rays(V); d/=np.linalg.norm(d,axis=-1,keepdims=True); u=(np.arctan2(d[...,1],d[...,0])/(2*np.pi))%1*4096-.5; v=(.5-np.arcsin(np.clip(d[...,2],-1,1))/np.pi)*2048-.5; sky=cv2.remap(neb,u.astype('f4'),v.astype('f4'),cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)*.85
            s=D@R.T; ok=s[:,2]>.2; x=W/2+fo*s[ok,0]/s[ok,2]; y=H/2+fo*s[ok,1]/s[ok,2]; m=mag[ok]*(1+.25*np.sin(tw[ok]+f*.13)); st=np.zeros((H,W,3),'f4'); splat(st,x,y,(tint[ok]*m[:,None]).astype('f4')); big=m>1.1; st=st*1.3+cv2.GaussianBlur(st,(0,0),1.1)*1.6
            for X,Y,M,T in zip(x[big],y[big],m[big],tint[ok][big]):
                if 0<X<W and 0<Y<H: flare(st,X,Y,.35*M,5+5*M,T.astype('f4'))
            sky=sky+st
        else:
            d=rays(V); el=d[...,2]/np.linalg.norm(d,axis=-1); k=ss(el,-.02,.62)[...,None]; sky=C('CDEFFF')*(1-k)+C('2D9BF0')*k
        x=a[...,:3]+(1-a[...,3:4])*sky
        # players: CS2's own matte where the map is unchanged; behind the broken wall, the unblocked one tested against Blender's depth
        if MODE=='space':
            fl=2.4*np.exp(-max(t1,0)/.35) if t1>=0 else 0
            pg=lambda c:(lum(c)*.25+c*.75)*np.float32([.86,.90,1.08])*.95+c*np.float32([1,.62,.3])*fl*1.6
            fg2=1.5*np.exp(-max(t1,0)/.16) if t1>=0 else (.10*ss(f,165,190) if f>165 else 0); vg=lambda c:(lum(c)*.2+c*.8)*np.float32([.80,.86,1.10])*.92+c*np.float32([1,.72,.45])*fg2
        else: pg=lambda c:c*(1.35 if f>=K2 else 1.08); vg=lambda c:c*1.04
        p=L['players']
        if MODE=='toy' and f>=K2:
            Zp=exr.read(f'{layers.T}/depthPlayers/{f:05d}.exr')[1][:,0]; Zp=cv2.erode(Zp,np.ones((3,3),'u1')); X,Y,_=proj(V,np.array([[x_,-1784.,z_] for x_ in(478,868) for z_ in(-420,-218)])); mk=np.zeros((H,W),'f4'); cv2.rectangle(mk,(int(X.min()),int(Y.min())),(int(X.max()),int(Y.max())),1.,-1); vis=cv2.GaussianBlur(((Zp<Zb+3)&(Zp<900)).astype('f4'),(0,0),.6); vis=np.clip(vis*1.6-.3,0,1); o=L['playersOpen']*(vis)[...,None]; mk=mk[...,None]; p=o*mk+p*(1-mk)
        q,al=layer(p,pg); x=q+x*(1-al); Zs=np.where(al[...,0]>.4,np.minimum(Zb,1e9),Zb)
        x=(space_fx if MODE=='space' else toy_fx)(x.astype('f4'),Zs,V,f)
        q,al=layer(L['viewModel'],vg); x=q+x*(1-al)
        b,w=L['particlesBlack'],L['particlesWhite']; tr=np.clip(w-b,0,1).min(-1,keepdims=True); bl=zf.lin(np.clip(b,0,1)).astype('f4')
        if MODE=='space': bl=np.stack([bl[...,2]+.30*bl[...,0],bl[...,1]*.72+.06*bl[...,0],bl[...,0]*1.5+bl[...,2]],-1)*1.5
        x=x*tr+bl*1.15; x=bloom(x.astype('f4'),.17 if MODE=='space' else .06,.9 if MODE=='space' else 1.05); y=zf.srgb(tone(x))
        if MODE=='space': r=np.hypot((xx-W/2)/W,(yy-H/2)/H); y=y*(1-.38*ss(r,.35,.75))[...,None]
        am,ts=(15,t1) if MODE=='space' and t1>=0 and t2<0 else (4,t2) if MODE=='space' else (11,t2)
        if 0<=ts<.8: k=am*np.exp(-ts/.17); z=1+k/520; M=np.float32([[z,0,W/2*(1-z)+k*np.sin(f*2.3)],[0,z,H/2*(1-z)+k*np.cos(f*3.1)*.8]]); y=cv2.warpAffine(y.astype('f4'),M,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
        nz=np.random.default_rng(f).normal(0,.0045,(H,W,1)); cv2.imwrite(f'{OD}/{f:05d}.png',(np.clip(y+nz,0,1)[...,::-1]*255+.5).astype('u1'),[cv2.IMWRITE_PNG_COMPRESSION,2])
main()
