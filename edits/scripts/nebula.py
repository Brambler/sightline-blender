"""nebula.npy: 4096x2048 linear sky by Source direction (u=azimuth/360, v=0 at the zenith); nebula.hdr is the same picture for Blender's lighting."""
import numpy as np,cv2
W,H=4096,2048; rng=np.random.default_rng(5); G=rng.random((64,64,64)).astype('f4')
az=(np.arange(W)+.5)/W*2*np.pi; el=np.pi/2-(np.arange(H)+.5)/H*np.pi; D=np.stack([np.cos(el)[:,None]*np.cos(az),np.cos(el)[:,None]*np.sin(az),np.repeat(np.sin(el)[:,None],W,1)],-1).astype('f4')
def vn(P):
    i=np.floor(P).astype(int); f=P-i; f=f*f*(3-2*f); r=0
    for a in(0,1):
        for b in(0,1):
            for c in(0,1): r=r+G[(i[...,0]+a)&63,(i[...,1]+b)&63,(i[...,2]+c)&63]*(f[...,0] if a else 1-f[...,0])*(f[...,1] if b else 1-f[...,1])*(f[...,2] if c else 1-f[...,2])
    return r
def fbm(P,o=7,g=.55):
    s=0;a=1;t=0
    for k in range(o): s=s+a*vn(P*2**k+k*17.3); t+=a; a*=g
    return s/t
ss=lambda x,a,b:(lambda t:t*t*(3-2*t))(np.clip((x-a)/(b-a),0,1))
w=np.stack([fbm(D*2.1+k*9.7,5) for k in range(3)],-1)-.5; P=D*2.6+w*1.9; a=fbm(P+3); b=fbm(P*1.7+31); dust=fbm(P*2.4+61,7,.6)
n=np.array([.35,.25,.9]); n/=np.linalg.norm(n); band=np.exp(-((D@n-.42)/.34)**2)   # the bright river of gas, arching over the lane
m=ss(a,.43,.72)*(.25+band); C=lambda h:np.array([((int(h[i:i+2],16)/255+.055)/1.055)**2.4 for i in(0,2,4)],'f4')
sky=C('060818')*1.+m[...,None]*(C('7A2BE0')*.55+ss(b,.45,.7)[...,None]*C('FF3FA0')*.8)+(ss(b,.52,.78)*band*.9)[...,None]*C('1FB6FF')*.7+(ss(a,.6,.8)*band)[...,None]*C('FFC9A0')*.8
sky*=(1-.8*ss(dust,.5,.68)*band)[...,None]; mw=np.exp(-((D@n-.42)/.12)**2)*fbm(D*6+5); sky+=(mw*.10)[...,None]*C('CFC4FF'); sky=sky.astype('f4')
np.save('nebula.npy',sky); cv2.imwrite('nebula.hdr',cv2.resize(sky,(2048,1024),interpolation=cv2.INTER_AREA)[...,::-1])
cv2.imwrite('nebula.jpg',(np.clip(cv2.resize(sky,(1600,800)),0,1)**(1/2.2)*255)[...,::-1])
