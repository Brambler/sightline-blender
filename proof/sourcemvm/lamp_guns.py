"""CS2's muzzle light on the gun, frame by frame from each shot, averaged over a clip's shots. The video offset is where the picture brightens best in step with the shots (32 for the AK clip)."""
import cv2,numpy as np,json,glob,os
from concurrent.futures import ThreadPoolExecutor
def run(a):
    take,file,kind=a; v=cv2.VideoCapture(glob.glob(os.environ['SOURCEMVM']+f'/takes/capture-{take}/*/beauty/everything.mp4')[0]); G=[]
    while True:
        ok,f=v.read()
        if not ok: break
        f=cv2.resize(f,(480,270),interpolation=cv2.INTER_AREA)[120:270,230:470].astype(np.float32); G.append((np.clip(f[...,2]-f[...,0],0,255)).ravel()[::3])
    G=np.array(G); S=[s for s,k in json.load(open(f'fx/shots-{file}.json'))['shots'] if k==kind]
    m=G.mean(1); warm=m-np.array([np.percentile(m[max(0,i-12):i+13],10) for i in range(len(m))]); out=[]
    def prof(o): return [np.mean([warm[s+k+o] for s in S if 0<=s+k+o<len(warm)]) for k in range(-1,8)]
    best=max(range(0,70),key=lambda o:sum(prof(o)[2:5])-sum(prof(o)[0:2])); gaps=np.diff(S)
    return kind,len(S),'shots, frames apart',int(gaps.min()),'to',int(gaps.max()),'| video offset by brightness',best,'| frames',len(G),'| warmth from -1:',' '.join('%.1f'%x for x in prof(best)),'| at 32:',' '.join('%.1f'%x for x in prof(32))
for r in ThreadPoolExecutor(3).map(run,[('nopredict','ak','ak47'),('mp9','mp9','mp9'),('scout','scout','glock')]): print(*r)
