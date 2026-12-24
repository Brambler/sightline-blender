import numpy as np,cv2,json,subprocess,os,wave
from pathlib import Path
from finish import compose,push
from print import cam,project,HIT,DOOR
cv2.setNumThreads(1)
file='page/paper-recoil.mp4';data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=duration,codec_name,width,height,nb_frames,r_frame_rate,pix_fmt,sample_rate:format=size,duration','-of','json',file]));print(data,flush=True);v,a=data['streams'];assert v['nb_frames']=='490' and v['r_frame_rate']=='60/1' and a['codec_name']=='aac' and v['pix_fmt']=='yuv420p'
raw=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',file,'-map','0:a','-f','s16le','-']),'<i2').astype('f4').reshape(-1,2);w=wave.open('remaster.wav');ref=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('f4').reshape(-1,2);r=raw[:len(ref)];assert np.corrcoef(r.ravel(),ref.ravel())[0,1]>.965;print('audio correlation',round(np.corrcoef(r.ravel(),ref.ravel())[0,1],4),'peak',np.max(np.abs(raw))/32768)
for f,pt in [(191,HIT),(373,DOOR)]:
 x,y,z=project(cam(f),pt);t=push(f)@np.array([x,y,1]);print(f,'hit on raw/edited',np.round([x,y]),np.round(t),'depth',round(float(z)));
 for i in [f-1,f]:
  part=cv2.imread(f'mattes/particlesBlack{i}.png')[360:810,870:1410,0];print(i,'muzzle intensity',int(part.sum()));assert (part.sum()>500000)==(i==f)
L=np.load('stats.npy');print('max motion frame ids',np.argsort(-L[:,2])[:12],'luma range',np.round(L[:,0].min()),np.round(L[:,0].max()),'min SD',round(L[:,1].min()));assert np.min(L[1:,2])>.01
vc=cv2.VideoCapture(file);prev=None;errs=[];diff=[];selected=(0,58,59,60,101,143,159,184,190,191,192,196,202,210,220,236,260,290,318,348,369,372,373,375,377,382,388,393,399,405,416,428,438,454,475,489);thumbs=[];crops=[];check=[]
for f in range(490):
 ok,img=vc.read();assert ok and img.shape==(1080,1920,3);sm=cv2.resize(img,(320,180),interpolation=cv2.INTER_AREA);ref=compose(cv2.imread('final/%05d.png'%f),f);refsm=cv2.resize(ref,(320,180),interpolation=cv2.INTER_AREA);errs.append(cv2.absdiff(sm,refsm).mean());diff.append(cv2.absdiff(sm,prev).mean() if f else 0);prev=sm
 if f in selected:thumbs.append(cv2.resize(img,(288,162),interpolation=cv2.INTER_AREA))
 if f in [189,190,191,192,194,198,201,211,372,373,374,375,376,378,382,385,390,395,400,405]:crops.append(img[430:676,706:1076]);
 if 376<=f<=405:
  op=cv2.imread(f'mattes/playersOpen{f}.png',-1);m=np.zeros((1080,1920),'u1');m[524:614,926:1017]=op[524:614,926:1017,3];m=compose(m,f)>170;dark=(cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)<105)&m;check.append((f,m.sum(),dark.sum()/max(1,m.sum())))
assert not vc.read()[0];vc.release();print('worst decoded mean error',round(max(errs),3),'at',np.argmax(errs),'smallest frame delta',round(min(diff[1:]),3),'at',np.argmin(diff[1:])+1);print('second player dark silhouette coverage',[(f,int(n),round(float(k),2)) for f,n,k in check if f%4==0 or k<.66]);print('lowest',min(check,key=lambda v:v[2]));assert max(errs)<5 and min(diff[1:])>0
for name,L,n in [('qa',thumbs,5),('hits',crops,4)]:
 while len(L)%n:L.append(np.zeros_like(L[0]))
 cv2.imwrite(name+'.jpg',np.vstack([np.hstack(L[k:k+n]) for k in range(0,len(L),n)]),[cv2.IMWRITE_JPEG_QUALITY,94])
