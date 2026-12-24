from pathlib import Path
import numpy as np, cv2, subprocess, math,sys,os,wave,json
cv2.setNumThreads(2)
def ss(f,a,b):
 t=np.clip((f-a)/(b-a),0.,1.);return t*t*(3-2*t)
def push(f):
 a=.35*ss(f,161,191)*(1-ss(f,196,226));b=.54*ss(f,352,374)*(1-ss(f,395,428));t=f-(191 if f<350 else 373);r=math.exp(-t*.19) if 0<=t<=25 else 0;z=1+a+b+.053*r
 return np.float32([[z,0,960*(1-z)-(a+b)*148+6*r*math.sin(t*2.5)],[0,z,540*(1-z)-(a+b)*67+8*r*math.cos(t*2)]])
def compose(img,f):
 M=push(f);return img if M[0,0]==1 else cv2.warpAffine(img,M,(1920,1080),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
def mix():
 w=wave.open(open('take.txt').read().strip()+'/audio.wav');sr=w.getframerate();assert (sr,w.getnchannels(),w.getsampwidth())==(44100,2,2);n=490*735;raw=np.frombuffer(w.readframes(n),'<i2').astype('f8').reshape(n,2)/32768; t=np.arange(n)/sr
 # Remaster only the original game recording. Duck just before the two reports, leave the attack dry and use short stereo reflections of each decay.
 y=raw.copy();level=np.ones(n)
 for i in (191,373):
  dt=t-i/60;level*=1-.48*ss(dt,-.41,-.12)*(1-ss(dt,-.05,0));level+=.38*ss(dt,-.01,.005)*(1-ss(dt,.14,.39));tail=raw*(ss(dt,0,.004)*(1-ss(dt,.16,.32)))[:,None]
  for lag,vol in [(.103,.23),(.181,.15),(.324,.08)]:
   k=round(lag*sr);y[k:]+=tail[:-k,::-1]*vol
 y=np.tanh(y*(level*11)[:,None])*.96;y*=(ss(t,0,.02)*(1-ss(t,t[-1]-.20,t[-1])))[:,None];print('audio peak',np.max(abs(y)),flush=True)
 with wave.open('remaster.wav','wb') as out:out.setparams((2,2,sr,0,'NONE','not compressed'));out.writeframes(np.int16(y*32767).tobytes())
def encode():
 assert all(Path(f'final/{f:05d}.png').exists() for f in range(490));mix();path='page/paper-recoil.mp4';assert not Path(path).exists()
 args=['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s:v','1920x1080','-r','60','-i','-','-i','remaster.wav','-map','0:v','-map','1:a','-c:v','libx264','-crf','17','-preset','medium','-profile:v','high','-level','4.2','-maxrate','23M','-bufsize','30M','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-g','30','-threads','6','-c:a','aac','-b:a','192k','-movflags','+faststart','-map_metadata','-1',path]
 pr=subprocess.Popen(args,stdin=subprocess.PIPE);prev=None;stats=[]
 for f in range(490):
  a=cv2.imread(f'final/{f:05d}.png');assert a.shape==(1080,1920,3);b=compose(a,f);pr.stdin.write(b.tobytes());s=cv2.resize(b,(320,180),interpolation=cv2.INTER_AREA);stats.append([s.mean(),s.std(),cv2.absdiff(prev,s).mean() if f else 0]);prev=s
 pr.stdin.close();assert pr.wait()==0;np.save('stats.npy',stats)
if __name__=='__main__':encode()
