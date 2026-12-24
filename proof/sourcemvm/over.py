import cv2,numpy as np
lin=lambda s:np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4); enc=lambda l:np.where(l<=.0031308,l*12.92,1.055*np.maximum(l,0)**(1/2.4)-.055)
def over(world,gun):
    w=cv2.imread(world).astype('f4')/255; g=cv2.imread(gun,-1).astype('f4')/65535; a=g[...,3:]
    return np.clip(enc(lin(g[...,:3])*a+lin(w)*(1-a))*255+.5,0,255).astype('u1')
