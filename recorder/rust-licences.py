"""rust-licences.py <source folder> <out folder>: the licence text of every Rust package compiled into the hook, from the
packages cargo already has on this PC (nothing is downloaded). Writes rust-crates.txt and rust-licences.txt."""
import collections, hashlib, json, os, re, subprocess, sys
src, out = sys.argv[1:3]
run = lambda *a: subprocess.run(['cargo', *a, '--offline', '--locked'], cwd=src, capture_output=True, text=True, encoding='utf8', check=True).stdout
meta = {(p['name'], p['version']): p for p in json.loads(run('metadata', '--format-version', '1', '--filter-platform', 'x86_64-pc-windows-msvc'))['packages']}
tree = run('tree', '-p', 'afx_hook_source2', '-e', 'normal', '--target', 'x86_64-pc-windows-msvc', '--prefix', 'none', '-f', '{p}')
names = sorted({(m[1], m[2]) for m in re.finditer(r'^(\S+) v(\S+)', tree, re.M)})
texts, lines, none = collections.OrderedDict(), [], []
for key in names:
    p = meta[key]; d = os.path.dirname(p['manifest_path'])
    if p['source'] is None: continue
    lines.append(f"{key[0]} v{key[1]} | {p['license'] or 'file: ' + str(p['license_file'])}")
    found = sorted(f for f in os.listdir(d) if re.match(r'(?i)(licen[sc]e|copying|copyright|notice|unlicense)', f) and os.path.isfile(os.path.join(d, f)))
    if not found and p['source'].startswith('git+'): # one text for all of a repository's packages, at its top
        while not found and os.path.basename(os.path.dirname(os.path.dirname(d))) != 'git' and len(d) > 4:
            d = os.path.dirname(d); found = sorted(f for f in os.listdir(d) if re.match(r'(?i)(licen[sc]e|copying|unlicense)', f) and os.path.isfile(os.path.join(d, f)))
    if not found: none.append(f"{key[0]} v{key[1]} | {p['license']} | {', '.join(p['authors']) or 'no authors named'} | {p['repository']}")
    for f in found:
        t = open(os.path.join(d, f), encoding='utf8', errors='replace').read().replace('\r\n', '\n').strip()
        texts.setdefault(re.sub(r'\s+', ' ', t), [t, []])[1].append(f'{key[0]} v{key[1]} ({f})')
open(os.path.join(out, 'rust-crates.txt'), 'w', encoding='utf8', newline='\n').write('\n'.join(lines) + '\n')
with open(os.path.join(out, 'rust-licences.txt'), 'w', encoding='utf8', newline='\n') as o:
    for t, who in texts.values(): o.write('=' * 100 + '\n' + '\n'.join(who) + '\n' + '-' * 100 + '\n' + t + '\n\n')
    if none: o.write('=' * 100 + '\nNo licence file in the package itself; the licence it names, its authors and its address:\n' + '\n'.join(none) + '\n')
print(len(lines), 'packages,', len(texts), 'different texts,', len(none), 'without a text:'); print('\n'.join(none))
