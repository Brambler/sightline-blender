"""Lay the clean gun over every finished frame, then make the compare video. Run once all 255 frames exist."""
import cv2,glob,os,subprocess,numpy as np
from concurrent.futures import ThreadPoolExecutor
from over import over
N=255; os.makedirs('bl/final',exist_ok=True); m=[f for f in range(1,N+1) if cv2.imread(f'bl/vid4/{f:04d}.png') is None]; assert not m,m
v=cv2.VideoCapture(glob.glob('capture-nopredict/Blender_*/beauty/everything.mp4')[0]); [v.read() for _ in range(33)]; C=[cv2.resize(v.read()[1],(960,540),interpolation=cv2.INTER_AREA) for _ in range(N)]
def one(f): cv2.imwrite(f'bl/final/{f:04d}.png',np.vstack([over(f'bl/vid4/{f:04d}.png',f'bl/gunfinal/{f:04d}.png'),C[f-1]]))
list(ThreadPoolExecutor(6).map(one,range(1,N+1)))
s=[cv2.resize(cv2.imread(f'bl/final/{f:04d}.png')[:540],(480,270)) for f in range(1,N+1,9)]; s=s[:28]; s+=[s[-1]*0]*(28-len(s)); cv2.imwrite('bl/sheet4.jpg',np.vstack([np.hstack(s[i:i+4]) for i in range(0,28,4)]))
