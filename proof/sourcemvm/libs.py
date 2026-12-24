"""What a saved scene still links from other .blend files, and any path that leaves its folder. <scene.blend>; prints counts and file kinds, not names of players."""
import bpy,sys,os,collections
f=sys.argv[sys.argv.index('--')+1]; bpy.ops.wm.open_mainfile(filepath=f,load_ui=False)
c=collections.Counter(); ex=collections.defaultdict(list)
for coll in(getattr(bpy.data,p.identifier) for p in bpy.data.bl_rna.properties if p.type=='COLLECTION'):
    for i in coll:
        l=getattr(i,'library',None)
        if l: c[(type(i).__name__,i.users>0)]+=1; len(ex[l.name])<2 and ex[l.name].append(type(i).__name__)
print('INFO libraries',len(bpy.data.libraries),'| linked things by kind and in use',dict(c))
for l in bpy.data.libraries: print('INFO lib',os.path.basename(l.filepath),'users',l.users,'inside folder',bpy.path.abspath(l.filepath).replace('\\','/').startswith(os.path.dirname(f).replace('\\','/')),'packed',bool(l.packed_file),'archive',getattr(l,'is_archive',None),'ids',len(l.users_id),ex.get(l.name))
