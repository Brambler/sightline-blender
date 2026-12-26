"""reader-licences.py <BlenderSmokeDemo.exe> <out folder>: the licence text of everything built into the two demo readers,
from what Go and cargo already have on this PC (nothing is downloaded). Writes reader-licences.txt."""
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
exe, out = sys.argv[1:3]
texts = collections.OrderedDict()


def said(*command, **more):
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=True, **more).stdout


def keep(who, folder):
    found = sorted(f for f in Path(folder).iterdir() if re.match(r"(?i)(licen[sc]e|copying|notice|unlicense)", f.name) and f.is_file())
    if not found:
        raise SystemExit(f"{who} has no licence text")
    for f in found:
        text = f.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").strip()
        texts.setdefault(re.sub(r"\s+", " ", text), (text, []))[1].append(f"{who} ({f.name})")


# The smoke reader is Go. Its file names every module in it.
cache = Path(said("go", "env", "GOMODCACHE").strip())
keep("BlenderSmokeDemo.exe: Go's own library", said("go", "env", "GOROOT").strip())
for name, version in re.findall(r"^\s*dep\s+(\S+)\s+(\S+)", said("go", "version", "-m", exe), re.M):
    keep(f"BlenderSmokeDemo.exe: {name} {version}", cache / re.sub("[A-Z]", lambda m: "!" + m[0].lower(), f"{name}@{version}"))
# The bullet reader is Rust.
here = {"cwd": ROOT / "tools" / "extras"}
target = "x86_64-pc-windows-msvc"
about = json.loads(said("cargo", "metadata", "--format-version", "1", "--offline", "--locked", "--filter-platform", target, **here))
tree = said("cargo", "tree", "--offline", "--locked", "-e", "normal", "--target", target, "--prefix", "none", "-f", "{p}", **here)
wanted, none = set(re.findall(r"^(\S+) v(\S+)", tree, re.M)), []
for p in sorted(about["packages"], key=lambda p: p["name"]):
    if p["source"] and (p["name"], p["version"]) in wanted:
        who = f"extras.exe: {p['name']} {p['version']}"
        try:
            keep(who, os.path.dirname(p["manifest_path"]))
        except SystemExit:
            none.append(f"{who} | {p['license']} | {', '.join(p['authors']) or 'no authors named'} | {p['repository']}")
line = "=" * 100
with open(Path(out) / "reader-licences.txt", "w", encoding="utf-8", newline="\n") as o:
    for text, who in texts.values():
        o.write("\n".join([line, *who, "-" * 100, text, "", ""]))
    if none:
        o.write("\n".join([line, "No licence file in the package itself; the licence it names, its authors and its address:", *none, ""]))
print(sum(len(w) for _, w in texts.values()), "files,", len(texts), "different texts, without a text:", none)
