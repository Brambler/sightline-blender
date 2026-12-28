"""The game's files, made by Source 2 Viewer's converter, into a folder that is kept: only whole ones. It may be stopped halfway, and a
half picture would stay, since what is there is never asked for again."""
import hashlib,os,subprocess
from sightline_blender import short
def whole(path):
    """Whether a made file has its end. Text has none to look for: it is written in one go."""
    with open(path,'rb') as f:
        head=f.read(12); size=f.seek(0,2)
        if path.endswith('.png'): f.seek(max(0,size-12)); return f.read()==b'\0\0\0\0IEND\xaeB`\x82'
        return size==int.from_bytes(head[8:12],'little') if path.endswith('.glb') else size>0
def kept(folder,name):
    """Where the file with this name of the game's is in a folder that has them side by side, under short names."""
    stem,end=os.path.splitext(name.replace('\\','/').lower()); return os.path.join(folder,hashlib.sha256(stem.encode()).hexdigest()[:24]+end)
def export(cli,package,names,folder,*more,seconds=600,flat=False):
    """Make the game's files `names` in `folder`, under their own names there or, `flat`, where `kept` says."""
    os.makedirs(folder,exist_ok=True)
    with short.room(folder) as part:
        subprocess.run([str(cli),'-i',str(package),'-o',part,'-d','-f',','.join(n+'_c' for n in names),*more],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=seconds)
        for at,_,made in os.walk(part):
            for n in made:
                f=os.path.join(at,n); to=kept(folder,os.path.relpath(f,part)) if flat else os.path.join(folder,os.path.relpath(f,part))
                if whole(f): os.makedirs(os.path.dirname(to),exist_ok=True); short.put(f,to)
