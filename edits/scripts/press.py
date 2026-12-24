from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import time,cv2,sys,os,numpy as np,psutil
from print import draw
cv2.setNumThreads(1)
def frame(f):
 p=Path(f'final/{f:05d}.png');q=Path(f'block/{f:05d}.z');t=time.monotonic()
 if p.exists():return f
 while not q.exists():
  if time.monotonic()-t>60:raise RuntimeError(f'No plate {f}')
  time.sleep(.6)
 if psutil.virtual_memory().available<3*2**30:raise RuntimeError('memory floor')
 img=draw(f); assert img.shape==(1080,1920,3) and img.std()>25
 tmp=p.with_suffix('.tmp.png');assert cv2.imwrite(str(tmp),img,[cv2.IMWRITE_PNG_COMPRESSION,1]);os.replace(tmp,p);return f
if __name__=='__main__':
 Path('final').mkdir(exist_ok=True);t=time.monotonic();F=sorted(range(490),key=lambda f:(not Path(f'block/{f:05d}.z').exists(),f not in [0,50,145,188,190,191,192,195,203,212,218,224,232,250,280,319,360,372,373,375,379,385,392,400,410,420,430,440,450,462,470,478,489],f))
 with ProcessPoolExecutor(3) as pool:
  for i,f in enumerate(pool.map(frame,F)):
   if i%40==0 or i==489:print(i+1,f,round(time.monotonic()-t,1),flush=True)
