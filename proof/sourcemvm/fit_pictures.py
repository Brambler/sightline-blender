"""Makes the smaller pictures fit.py asked for. <folder with fit.json>"""
import os; os.environ['OPENCV_IO_ENABLE_OPENEXR']='1'   # before cv2
import cv2,json,sys
from concurrent.futures import ThreadPoolExecutor
cv2.setNumThreads(1); J=json.load(open(sys.argv[1]+'/fit.json')); [os.makedirs(os.path.dirname(b),exist_ok=True) for _,b,_ in J]
def one(j):
    a,b,m=j; x=cv2.imread(a,cv2.IMREAD_UNCHANGED); h,w=x.shape[:2]; k=m/max(h,w); return os.path.exists(b) or cv2.imwrite(b,cv2.resize(x,(max(1,round(w*k)),max(1,round(h*k))),interpolation=cv2.INTER_AREA),[cv2.IMWRITE_EXR_TYPE,cv2.IMWRITE_EXR_TYPE_HALF] if b.endswith('.exr') else [])
print(sum(ThreadPoolExecutor(6).map(one,J)),'of',len(J),'pictures made')
