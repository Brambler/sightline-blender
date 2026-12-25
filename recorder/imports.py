"""imports.py <dll>...: every imported function whose name could write, move or remove a file or setting, beyond the guarded ones."""
import re, struct, sys; exec(open(sys.argv[1], encoding="utf-8").read().split("\nNET = ")[0])
G=set("CreateFileW CreateFileA CreateFile2 ReplaceFileW CreateDirectoryW CopyFileW MoveFileExW DeleteFileW DeleteFileA SetFileInformationByHandle CreateNamedPipeA fopen fopen_s _wfopen _wfopen_s".split())
W=re.compile(r'File|Directory|Link|Pipe|Profile|Reg[A-Z]|Mailslot|Volume|Storage|Nt[A-Z]|Zw|Rtl.*Path|remove|rename|mkdir|rmdir|unlink|open|creat|tmp|temp|chmod|fs_|Process|Exec|system|spawn|Save|Device|Mapping|Txf|Transact|Stg|SHCreate',re.I)
for p in sys.argv[2:]:
    _, imp, _ = pe(p); print('==', p)
    for d, fs in sorted(imp.items()):
        x=[f for f in fs if W.search(f) and f not in G and '_Fiopen' not in f]
        if x: print(' ', d, *x)
        o=[f for f in fs if f[0]=='#']
        if o: print('  by number', d, *o)
