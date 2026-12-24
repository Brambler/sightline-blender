"""Searches a saved .blend, uncompressed, for a recording's player names and SteamIDs. search.py <scene.blend> <take folder>. Prints counts, never a name."""
import sys,re,os,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import private
import zstandard
A=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
d=open(A[0],'rb').read(); d=zstandard.ZstdDecompressor().stream_reader(d,read_across_frames=True).read() if d[:4]==b'\x28\xb5\x2f\xfd' else d
assert d[:7]==b'BLENDER','not a .blend'
own=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(A[0]))))   # this computer's own work folder: a nickname can be a word in its path
for s in{own,own.replace(os.sep,'/')}: d=d.replace(s.encode(),b'')
N=private.found_in(A[1]); C=collections.Counter()
for k in N:
    for enc in('utf8','utf-16-le'):
        b=k.encode(enc); n=len(re.findall(rb'(?<![A-Za-z0-9])'+re.escape(b)+rb'(?![A-Za-z0-9])',d)) if len(k)<5 else d.count(b)
        if n: C[f'{N[k]} ({len(k)} letters)']+=n
ids=len(re.findall(rb'7656119\d{10}',d)); paths=len(re.findall(rb'[A-Za-z]:[\\/]Users[\\/]\w+',d)); stand=len(re.findall(rb'Player \d+',d))
print('searched',round(len(d)/2**20),'MB for',len(N),'names and ids | names found',dict(C),'| SteamIDs',ids,'| user folders',paths,'| stand-ins',stand); sys.exit(bool(C or ids))
