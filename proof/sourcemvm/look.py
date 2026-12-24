import subprocess,glob,sys,numpy as np
from PIL import Image
T=list(map(int,open('smvm/ticks.txt').read().split())); tag=sys.argv[3] if len(sys.argv)>3 else 'normal'; mp=glob.glob(f'smvm/capture-{tag}/Blender_*/beauty/everything.mp4')[0]; rows=[]
for t in map(int,sys.argv[2].split(',')):
    n=T.index(t)+33; subprocess.run(['ffmpeg','-v','error','-y','-i',mp,'-vf',f'select=eq(n\\,{n})','-frames:v','1','smvm/bl/b.png'])
    b=np.asarray(Image.open('smvm/bl/b.png').convert('RGB')); a=np.asarray(Image.open(f'{sys.argv[1]}/fp-{t}.png').convert('RGBA')).astype(float); m=a[...,3]>127
    e=m^np.roll(m,1,0)|m^np.roll(m,1,1); e|=np.roll(e,1,0)|np.roll(e,1,1); o=b.copy(); o[e]=(0,255,0); g=a[...,:3]*a[...,3:]/255+90*(1-a[...,3:]/255)
    s=(slice(420,1080),slice(960,1920)); rows.append(np.hstack([b[s],o[s],g.astype('uint8')[s]]))
Image.fromarray(np.vstack(rows)).resize((1920,440*len(rows))).save('smvm/bl/look.png')
