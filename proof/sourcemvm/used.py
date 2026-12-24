"""Writes the files a saved scene reads, relative to its folder, and stops if one is missing or lies elsewhere. <out.json>"""
import bpy,sys,os,json
here=os.path.dirname(bpy.data.filepath); U=set(); bad=[]
for i in bpy.data.images:
    if i.source=='GENERATED' or i.packed_file or not i.filepath or not i.users: continue
    p=i.filepath.replace('\\','/')
    if not p.startswith('//') or '..' in p: bad.append(os.path.basename(p)); continue
    p=p[2:]; U|={f'{os.path.dirname(p)}/{n}' for n in os.listdir(os.path.join(here,os.path.dirname(p)))} if i.source=='SEQUENCE' else {p}
for x in bpy.data.sounds:
    if x.filepath and not x.packed_file: U.add(x.filepath.replace('\\','/')[2:]) if x.filepath.startswith('//') else bad.append('sound')
bad+=[p for p in U if not os.path.isfile(os.path.join(here,p))]
assert not bad,f'missing or outside the folder: {len(bad)} {bad[:3]}'
json.dump(sorted(U),open(sys.argv[sys.argv.index('--')+1],'w')); print('INFO files used',len(U))
