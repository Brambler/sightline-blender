import struct,zlib,numpy as np
def read(p):
    b=open(p,'rb').read(); i=8; A={}
    while b[i]:
        j=b.index(b'\0',i); n=b[i:j].decode(); i=j+1; j=b.index(b'\0',i); t=b[i:j].decode(); i=j+1; s=struct.unpack_from('<I',b,i)[0]; i+=4; A[n]=(t,b[i:i+s]); i+=s
    i+=1; x0,y0,x1,y1=struct.unpack('<4i',A['dataWindow'][1]); W,H=x1-x0+1,y1-y0+1; comp=A['compression'][1][0]
    ch=[];c=A['channels'][1];k=0
    while c[k]: j=c.index(b'\0',k); ch.append((c[k:j].decode(),struct.unpack_from('<I',c,j+1)[0])); k=j+17
    lines={0:1,2:1,3:16}[comp]; n=-(-H//lines); off=struct.unpack_from(f'<{n}Q',b,i); out=np.zeros((H,len(ch),W),np.float32)
    assert all(t==2 for _,t in ch),ch
    for o in off:
        y,s=struct.unpack_from('<iI',b,o); d=b[o+8:o+8+s]; nl=min(lines,H-(y-y0)); size=nl*len(ch)*W*4
        if comp and s<size:
            r=np.frombuffer(zlib.decompress(d),np.uint8).astype(np.int64); r=np.cumsum(np.concatenate([r[:1],r[1:]-128]))&255; r=r.astype(np.uint8); h=(len(r)+1)//2; q=np.empty(len(r),np.uint8); q[0::2]=r[:h]; q[1::2]=r[h:]; d=q.tobytes()
        out[y-y0:y-y0+nl]=np.frombuffer(d,np.float32).reshape(nl,len(ch),W)
    return [c for c,_ in ch],out
if __name__=='__main__':
    import sys; n,o=read(sys.argv[1]); print(n,o.shape)
    for k,c in enumerate(n): a=o[:,k]; print(c,a.min(),np.percentile(a,[5,25,50,75,95]),a.max(),a[540,960],np.isnan(a).sum())
