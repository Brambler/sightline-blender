import zlib,numpy as np
def load(p): b=open(p,'rb').read(); s=np.frombuffer(b[:12],'<i4'); return np.frombuffer(zlib.decompress(b[12:]),'f2').reshape(s).astype('f4')
def srgb(x): x=np.clip(x,0,1); return np.where(x<=.0031308,x*12.92,1.055*np.power(x,1/2.4)-.055)
def lin(x): return np.where(x<=.04045,x/12.92,np.power((x+.055)/1.055,2.4))
