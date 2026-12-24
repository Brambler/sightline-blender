"""Keep only the open scene in a saved file, in place: <scene.blend>. The importer adds a second scene, "CS2 replay reference", whose strips point at the recording's own video and sound outside the folder; a sender refuses that, and the video shows names."""
import bpy,sys
f=sys.argv[sys.argv.index('--')+1]; bpy.ops.wm.open_mainfile(filepath=f,load_ui=False); D=bpy.data; s=bpy.context.scene
kinds=[p.identifier for p in D.bl_rna.properties if p.type=='COLLECTION']; names=lambda:{(k,i.name) for k in kinds for i in getattr(D,k) if hasattr(i,'name')}; a=names()
assert not s.sequence_editor or not len(s.sequence_editor.strips_all),'the scene itself has strips'
for x in [x for x in D.scenes if x!=s]: print('INFO removed scene',x.name); D.scenes.remove(x)
D.orphans_purge(do_local_ids=True,do_linked_ids=True,do_recursive=True); gone=sorted(a-names()); print('INFO gone',len(gone),gone[:12])
z=open(f,'rb').read(4)!=b'BLEN'; bpy.context.preferences.filepaths.save_version=0; bpy.ops.wm.save_as_mainfile(filepath=f,compress=z,relative_remap=False); print('INFO saved, compressed',z)
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import userpaths; print('INFO user folder names wiped',userpaths.wipe(f))   # last: saving writes them anew
