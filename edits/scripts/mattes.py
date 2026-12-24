import os,sys,subprocess,cv2,numpy as np,concurrent.futures as cf
from layers import T,F
os.makedirs('mattes',exist_ok=True);cv2.setNumThreads(1)
def loop(name):
 first=373 if name=='playersOpen' else 0
 a=F[name]=='mov';pf='rgba' if a else 'rgb24';c=4 if a else 3;sz=1080*1920*c
 pr=subprocess.Popen(['ffmpeg','-v','error','-threads','1','-i',f'{T}/{name}/video.{F[name]}','-an','-vf',f'select=gte(n\\,{first})','-fps_mode','passthrough','-frames:v',str(490-first),'-f','rawvideo','-pix_fmt',pf,'-'],stdout=subprocess.PIPE)
 for f in range(first,490):
    data=pr.stdout.read(sz);assert len(data)==sz
    frame=np.frombuffer(data,'u1').reshape(1080,1920,c);assert cv2.imwrite(f'mattes/{name}{f}.png',frame,[cv2.IMWRITE_PNG_COMPRESSION,1])
 assert pr.wait()==0;print(name,flush=True)
with cf.ThreadPoolExecutor(2) as pool:list(pool.map(loop,['viewModel','players','playersOpen','particlesWhite','particlesBlack']))
