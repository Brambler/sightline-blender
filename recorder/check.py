"""check.py <new hook.dll> [<old hook.dll>]: connections, addresses and names left in the file."""
import collections, getpass, hashlib, re, struct, sys

def pe(path):
    b = open(path, 'rb').read(); h = struct.unpack_from('<I', b, 60)[0]
    n, op = struct.unpack_from('<H', b, h + 6)[0], struct.unpack_from('<H', b, h + 20)[0]; o = h + 24
    S = [struct.unpack_from('<8sIIII', b, o + op + 40 * i) for i in range(n)]
    def f(r): return next(r - s[2] + s[4] for s in S if s[2] <= r < s[2] + max(s[1], s[3]))
    def z(p): return b[p:b.index(b'\0', p)].decode('latin1')
    d = lambda i: struct.unpack_from('<I', b, o + 112 + 8 * i)[0]
    imp = {}
    for i, size, name, thunk in ((1, 20, 3, 0), (13, 32, 1, 4)):
        if not d(i): continue
        p = f(d(i))
        while True:
            e = struct.unpack_from('<%dI' % (size // 4), b, p)
            if not e[name]: break
            q, fn = f(e[thunk] or e[4]), []
            while (v := struct.unpack_from('<Q', b, q)[0]):
                fn.append('#%d' % (v & 0xffff) if v >> 63 else z(f(v) + 2)); q += 8
            imp.setdefault(z(f(e[name])).lower(), []).extend(fn); p += size
    exp = []
    if d(0):
        p = f(d(0)); k, names = struct.unpack_from('<I', b, p + 24)[0], struct.unpack_from('<I', b, p + 32)[0]
        exp = [z(f(struct.unpack_from('<I', b, f(names) + 4 * i)[0])) for i in range(k)]
    return b, imp, exp

NET = re.compile(r'ws2|wsock|winhttp|wininet|urlmon|iphlp|dnsapi|websocket|rasapi|netapi|mswsock|qwave|webio|cronet|curl', re.I)
FIND = re.compile(r'(?:https?|wss?|ftp)://|www\.|\b' + re.escape(getpass.getuser()) + r'\b|[A-Za-z]:\\+Users\\|discord|hctracker|webhook|\.(?:com|org|net|io|gg)/', re.I)
API = re.compile(r'WinHttp|Internet(?:Open|Connect)|WSA(?:Startup|Socket|Connect)|URLDownload|getaddrinfo|ws2_32|winhttp|wininet|urlmon|AsyncWebRequest|tungstenite', re.I)
b, imp, exp = pe(sys.argv[1])
print('sha256', hashlib.sha256(b).hexdigest(), len(b), 'bytes')
print('network libraries imported:', [k for k in imp if NET.search(k)] or 'none')
print('imports:', ' '.join(sorted(imp)))
names = {x for v in imp.values() for x in v}
START = re.compile(r'^(CreateProcess|ShellExecute|WinExec|_w?system$|_w?popen|_w?spawn|_w?exec[lv]|SHOpenFolder|SHCreateProcess)')
print('starts programs or Explorer:', sorted(x for x in names if START.match(x)) or 'none')
# Every way to make, change, move or delete a file. AfxHookSource2/RecordingFolder.cpp guards the first group.
GUARDED = {'CreateFileW', 'CreateFileA', 'CreateFile2', 'ReplaceFileW', 'CreateDirectoryW', 'CopyFileW', 'MoveFileExW', 'DeleteFileW', 'DeleteFileA', 'SetFileInformationByHandle',
    'CreateNamedPipeA', 'fopen', 'fopen_s', '_wfopen', '_wfopen_s', '?_Fiopen@std@@YAPEAU_iobuf@@PEBDHH@Z', '?_Fiopen@std@@YAPEAU_iobuf@@PEB_WHH@Z'}
WRITE = re.compile(r'^(CreateFile(?!Mapping)|CreateDirectory|RemoveDirectory|CopyFile|MoveFile|ReplaceFile|DeleteFile|CreateHardLink|CreateSymbolicLink|SetFileInformation'
    r'|SetFileAttributes|WritePrivateProfile|WriteProfile|CreateNamedPipe|CallNamedPipe|SHFileOperation|SHCreateDirectory|SHCreateStream|OpenFile$|LZOpen|MiniDumpWrite|NtCreate|NtOpen|ZwCreate'
    r'|Reg(Set|Create|Delete)|SHSet|GdipSave|_?w?f(re)?open|_w?s?open|_w?creat|_wfsopen|_fsopen|_w?mkdir|_w?rmdir|_w?rename|rename|remove$|_w?remove|_w?unlink|_w?tmpfile|tmpfile|D3D\w*WriteBlob|\?_Fiopen)')
print('writes files, guarded:', sorted(names & GUARDED)); print('writes files or settings, NOT guarded:', sorted(x for x in names - GUARDED if WRITE.match(x)) or 'none')
print('shell32/ole32:', imp.get('shell32.dll'), imp.get('ole32.dll'))
text = [m.group().decode('latin1') for m in re.finditer(rb'[\x20-\x7e]{5,}', b)]
text += ['(wide) ' + m.group().decode('utf-16le') for m in re.finditer(rb'(?:[\x20-\x7e]\0){5,}', b)]
for what, rx in (('addresses and names', FIND), ('network calls by name', API)):
    c = collections.Counter()
    for s in text:
        for m in rx.finditer(s): c[('(wide) ' if s.startswith('(wide)') else '') + re.sub(r'\s+', ' ', s[max(0, m.start() - 50):m.end() + 70])] += 1
    print(f'--- {what}: {len(c)}')
    for s, n in sorted(c.items()): print(f'  {n}x {s}')
if len(sys.argv) > 2:
    b2, imp2, exp2 = pe(sys.argv[2])
    print('exports:', len(exp), 'the other:', len(exp2), 'same:', sorted(exp) == sorted(exp2))
    print('imports gone:', sorted(set(imp2) - set(imp)), 'new:', sorted(set(imp) - set(imp2)))
