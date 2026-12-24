"""Takes this computer's user folder names out of a saved .blend, and finds them. Blender keeps notes of where a model was first copied from, and the
place a file was saved at; both hold C:\\Users\\<name>. Runs on the finished file, because saving writes them anew. Same length, so nothing in the file moves.
In Blender (it brings zstandard): found(path) -> how many; wipe(path) -> how many were replaced."""
import re,os,struct
REST=re.compile(rb'(?:[Uu]sers|home)[\\/]{1,2}[^\\/\x00-\x1f"<>|:*?]+'); BEFORE=re.compile(rb'(?:[A-Za-z]:)?[\\/]{1,2}$')   # Windows, Mac and Linux
def read(path):
    d=open(path,'rb').read(); z=d[:4]==b'\x28\xb5\x2f\xfd'
    if z: import zstandard; d=zstandard.ZstdDecompressor().stream_reader(d,read_across_frames=True).read()
    assert d[:7]==b'BLENDER','not a .blend'; return d,z
def places(d):
    """(start, end) of every C:\\Users\\<name>, /Users/<name> and /home/<name>. Looks for the words first: a pattern over 500 MB takes minutes."""
    P=set()
    for w in(b'Users',b'users',b'home'):
        i=d.find(w)
        while i>=0:
            b=BEFORE.search(d[max(0,i-4):i]); m=b and REST.match(d[i:i+300])
            if m: P.add((i-len(b[0]),i+len(m[0])))
            i=d.find(w,i+1)
    return sorted(P)
def found(path): return len(places(read(path)[0]))
def wipe(path):
    d,z=read(path); P=places(d)
    if not P: return 0
    d=bytearray(d)
    for a,b in P: k=2 if d[a+1:a+2]==b':' else 1; d[a:b]=(b'X:' if k==2 else b'/')+b'_'*(b-a-k)
    with open(path+'.new','wb') as o:
        if not z: o.write(d)
        else:   # pieces of 1 MB and their table, as Blender writes them, so it can still skip through the file
            import zstandard; from concurrent.futures import ThreadPoolExecutor; v=memoryview(d); N=range(0,len(d),1<<20); t=[]
            with ThreadPoolExecutor(6) as E:
                for i,c in zip(N,E.map(lambda i:zstandard.ZstdCompressor(level=3).compress(v[i:i+(1<<20)]),N)): o.write(c); t.append(struct.pack('<II',len(c),min(1<<20,len(d)-i)))
            t=b''.join(t)+struct.pack('<IBI',len(N),0,0x8F92EAB1); o.write(struct.pack('<II',0x184D2A5E,len(t))+t)
    os.replace(path+'.new',path); return len(P)
