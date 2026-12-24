"""Game sound plus made-up effects. sound.py <space|toy> <n frames> out.wav"""
import sys,wave,numpy as np
M,n,o=sys.argv[1],int(sys.argv[2]),sys.argv[3]; w=wave.open(open('take.txt').read().strip()+'/audio.wav'); sr,ch=w.getframerate(),w.getnchannels(); g=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,ch).astype('f8')/32768; print(sr,ch,len(g)/sr,abs(g).max())
N=int(n/60*sr); g=g[:N]; g=np.pad(g,((0,N-len(g)),(0,0))); r=np.random.default_rng(1); e=np.zeros((N,2))
def lp(x,fc): 
    X=np.fft.rfft(x); f=np.fft.rfftfreq(len(x),1/sr); return np.fft.irfft(X/(1+(f/fc)**4)**.5,len(x))
def hp(x,fc): return x-lp(x,fc)
def add(x,t,pan=0.,k=1.):
    i=int(t*sr); x=x[:max(N-i,0)]; e[i:i+len(x),0]+=x*k*min(1,1-pan); e[i:i+len(x),1]+=x*k*min(1,1+pan)
T=lambda d:np.arange(int(d*sr))/sr
def boom(d,f0,f1,k): t=T(d); f=f1+(f0-f1)*np.exp(-t*9); return np.sin(2*np.pi*np.cumsum(f)/sr)*np.exp(-t*k)
if M=='space':
    t=T(.83); s=lp(r.normal(size=len(t)),2600)*(t/.83)**2.6; s+=.35*np.sin(2*np.pi*np.cumsum(2600-2000*(t/.83)**1.5)/sr)*(t/.83)**3; add(s,191/60-.83,0,.28)
    t=T(3.2); add(boom(3.2,120,32,1.5),191/60,0,.75); add(lp(r.normal(size=len(t)),900)*np.exp(-t*3.2)*3,191/60,0,.30); add(lp(r.normal(size=len(t)),220)*np.exp(-t*1.3)*6,191/60+.02,0,.22)
    for i in range(26): q=T(.5); f=r.uniform(1800,5200); add(np.sin(2*np.pi*f*q)*np.exp(-q*14),191/60+.15+r.exponential(.5),r.uniform(-.7,.7),.030)
    q=T(.6); add((np.sin(2*np.pi*(1400*q-900*q*q)))*np.exp(-q*9),373/60,-.1,.16); add(boom(.9,160,50,5),373/60,-.1,.35)
else:
    add(boom(1.1,170,48,4.5),373/60,-.1,.55); t=T(.5); add(lp(r.normal(size=len(t)),1500)*np.exp(-t*11)*2.5,373/60,-.1,.28)
    for i in range(210):   # plastic bricks: short, hollow clicks
        a=373/60+.03+abs(r.normal(0,.10)) if i<60 else 373/60+.22+r.gamma(2.2,.24); q=T(.09); f=r.uniform(900,3400); s=(np.sin(2*np.pi*f*q)+.6*np.sin(2*np.pi*f*1.63*q))*np.exp(-q*r.uniform(60,130))+hp(r.normal(size=len(q)),2500)*np.exp(-q*300)*.5; add(s,a,r.uniform(-.55,.35),r.uniform(.015,.07))
if ch==1: g=np.repeat(g,2,1)
m=g[:,:2]*4+e; m*=np.minimum(1,(np.arange(N)/sr/.05))[:,None]*np.minimum(1,(N-np.arange(N))/sr/.25)[:,None]; m=np.tanh(m*1.05); x=wave.open(o,'w'); x.setnchannels(2); x.setsampwidth(2); x.setframerate(sr); x.writeframes((np.clip(m,-1,1)*32000).astype('<i2').tobytes()); x.close(); print(o,abs(m).max())
