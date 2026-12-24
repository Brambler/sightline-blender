"""One recording to one folder that draws on another computer: scene.blend and textures/, with no names in it.
<take folder> <in tick> <out tick> <new folder> <settings.json> <extras.json or -> [<stand-in map .blend>]"""
import bpy,os,sys,glob,shutil,time,json,hashlib
h=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,h); import recording,settings
A=sys.argv[sys.argv.index('--')+1:]; take,a,b,out,st,ex=A[:6]; MV=os.environ['SOURCEMVM']; t=time.time(); os.makedirs(out); W=os.path.join(out,'work'); os.makedirs(W); q=json.load(open(st))
L=dict(importer_fixes=os.environ.get('IMPORTER_FIXES'),game='C:/Program Files (x86)/Steam/steamapps/common/Counter-Strike Global Offensive/game/csgo',cache=MV+'/cache',source2viewer=os.environ['LOCALAPPDATA']+'/Sightline/tools/vrf-cli-21.2/Source2Viewer-CLI.exe',sourcemvm=MV,map_data_tool=MV+'/src/build/source2-release/bin/x64/MapDataTool.exe')
r=recording.import_recording(take,L,W,int(a),int(b),options=q,tell=lambda m:print('INFO step',m,flush=True),map_file=A[6] if len(A)>6 else None,extras=None if ex=='-' else ex); print('INFO returned',r)
s=bpy.data.scenes[r['scene']]; recording.quality(s,settings.merge(q)); T=os.path.join(out,'textures'); os.makedirs(T); n=0; seen={}
def carry(p,folder='textures'):
    if p not in seen: seen[p]=f'//{folder}/'+hashlib.sha256(open(p,'rb').read()).hexdigest()[:24]+os.path.splitext(p)[1].lower(); shutil.copyfile(p,os.path.join(out,seen[p][2:]))
    return seen[p]
rows={}
for i in bpy.data.images:   # every picture the scene reads goes along, under a name that says nothing
    if i.source=='GENERATED' or i.packed_file or not i.filepath: continue
    p=bpy.path.abspath(i.filepath,library=i.library)
    if not os.path.isfile(p):
        if i.users: print('INFO missing picture in use',i.source,os.path.basename(p))
        continue
    if i.source=='SEQUENCE':   # one picture per frame or tick: the whole folder
        d=os.path.dirname(p)
        if d not in rows: rows[d]=f'smoke-{len(rows)+1}'; shutil.copytree(d,os.path.join(out,rows[d]))
        i.filepath=i.filepath_raw=f'//{rows[d]}/'+os.path.basename(p); n+=1; continue
    if i.source in('TILED','MOVIE'): raise RuntimeError('cannot carry a '+i.source)
    i.filepath=i.filepath_raw=carry(p); n+=1
for x in bpy.data.sounds: p=bpy.path.abspath(x.filepath); x.packed_file or os.path.isfile(p) and setattr(x,'filepath',carry(p))
for o in list(bpy.data.texts): bpy.data.texts.remove(o)
bpy.context.preferences.filepaths.save_version=0; f=os.path.join(out,'scene.blend'); s.render.filepath='//'; bpy.context.window.scene=s; bpy.ops.wm.save_as_mainfile(filepath=f,compress=True,relative_remap=False)
away=[i.name for i in bpy.data.images if i.users and i.source!='GENERATED' and not i.packed_file and i.filepath and not (i.filepath.startswith('//') and os.path.isfile(os.path.join(out,i.filepath[2:])))]
print('INFO saved',round(os.path.getsize(f)/2**20),'MB, pictures',n,'files',len(seen),'sequences',{v:len(os.listdir(os.path.join(out,v))) for v in rows.values()},'| pictures not carried',len(away),away[:4],'| volumes',len(bpy.data.volumes),'caches',len(bpy.data.cache_files),'libraries',len(bpy.data.libraries),'took %.0fs'%(time.time()-t))
if away: raise RuntimeError('some pictures would be missing elsewhere')
