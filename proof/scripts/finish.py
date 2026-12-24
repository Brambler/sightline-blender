"""Composite CS2's layers over the Blender frames; write the finished clip, a wipe against CS2's own frame, and a build-up of the layers."""
import sys,subprocess,numpy as np,cv2; sys.path.insert(0,'scripts'); import layers
def enc(path,w,h,extra=()): return subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r','60','-i','-',*extra,'-c:v','libx264','-preset','slow','-crf','19' if w>1300 else '23','-pix_fmt','yuv420p','-movflags','+faststart',path],stdin=subprocess.PIPE)
T=layers.T; au=['-i',T+'/audio.wav','-c:a','aac','-b:a','160k','-shortest']
A=enc('out/clip_1080.mp4',1920,1080,au); B=enc('out/clip_720.mp4',1280,720,au); C=enc('out/wipe_720.mp4',1280,720); D=enc('out/layers_720.mp4',1280,720)
K=('players','viewModel','particlesBlack','particlesWhite','hudBlack','hudWhite'); G=[layers.frames(k) for k in K]; M=layers.frames('main'); u=lambda x:(np.clip(x,0,1)*255+.5).astype('u1'); s=lambda x:cv2.resize(x,(1280,720),interpolation=cv2.INTER_AREA)
yy,xx=np.mgrid[:1080,:1920]; chk=np.where(((yy//40+xx//40)%2)[...,None],.32,.24).astype('f4')*np.ones(3,'f4')
for f in range(243):
    bg=cv2.imread(f'final/{f:05d}.png')[...,::-1].astype('f4')/255; L={k:next(g) for k,g in zip(K,G)}; m=next(M)
    c=u(layers.stack(bg,L)); A.stdin.write(c.tobytes()); c7=s(c); B.stdin.write(c7.tobytes()); m7=s(u(m))
    x=int(1280*(.5-.46*np.cos(2*np.pi*f/243))); w=c7.copy(); w[:,x:]=m7[:,x:]; w[:,max(x-2,0):x+2]=255; C.stdin.write(np.ascontiguousarray(w).tobytes())
    st=min(f//61,3)   # 0 map only, 1 cut-out layers alone, 2 + players and gun, 3 everything
    if st==0: q=u(bg)
    elif st==1: q=u(layers.stack(chk,L))
    elif st==2: q=u(layers.over(layers.over(bg,L['players'],True),L['viewModel'],True))
    else: q=c
    D.stdin.write(s(q).tobytes())
    if f in(0,40,88,130,200,242): cv2.imwrite(f'out/f{f}.png',c[...,::-1]); cv2.imwrite(f'out/cs{f}.png',u(m)[...,::-1]); cv2.imwrite(f'out/cut{f}.png',u(layers.stack(chk,L))[...,::-1])
for p in(A,B,C,D): p.stdin.close(); p.wait()
