import subprocess,numpy as np
T=open('take.txt').read().strip()
F={'viewModel':'mov','players':'mov','particlesBlack':'avi','particlesWhite':'avi','hudBlack':'avi','hudWhite':'avi','world':'avi'}
def frames(name,first=0,n=243):
    p=f'{T}/video.avi' if name=='main' else f'{T}/{name}/video.{F[name]}'; a=name in('viewModel','players'); pf='rgba64le' if a else 'rgb24'; c=4 if a else 3; dt=np.uint16 if a else np.uint8
    pr=subprocess.Popen(['ffmpeg','-v','error','-i',p,'-an','-vf',f'select=gte(n\\,{first})','-fps_mode','passthrough','-frames:v',str(n),'-f','rawvideo','-pix_fmt',pf,'-'],stdout=subprocess.PIPE)
    sz=1920*1080*c*dt().itemsize
    for _ in range(n):
        b=pr.stdout.read(sz)
        if len(b)<sz: break
        yield np.frombuffer(b,dt).reshape(1080,1920,c).astype(np.float32)/(65535 if a else 255)
    pr.stdout.close(); pr.wait()
def one(name,f): return next(frames(name,f,1))
def over(bg,l,premul): a=l[...,3:]; return l[...,:3]*(1 if premul else a)+bg*(1-a)
def stack(bg,L,premul=True,hud=True):
    x=over(bg,L['players'],premul); x=over(x,L['viewModel'],premul)
    x=x*np.clip(L['particlesWhite']-L['particlesBlack'],0,1)+L['particlesBlack']
    if hud: x=x*np.clip(L['hudWhite']-L['hudBlack'],0,1)+L['hudBlack']
    return np.clip(x,0,1)
