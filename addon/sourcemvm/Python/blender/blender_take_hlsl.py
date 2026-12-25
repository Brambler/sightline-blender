"""A paint shader's pixel stage from HLSL to the GLSL that blender_take_skins.py reads. New in Sightline's copy: see sourcemvm/README.md.

Source 2 Viewer prints a shader as HLSL, and as GLSL only when HLSL can't hold its settings block. Both come from SPIRV-Cross, which
writes the same statements either way, so names, types and a few functions are all that differ. What isn't known here is left as it is,
and the reader refuses it."""
import re

WORDS = {"lerp": "mix", "frac": "fract", "rsqrt": "inversesqrt", "ddx": "dFdx", "ddy": "dFdy", "atan2": "atan", "fmod": "hlsl_fmod",
         "ddx_coarse": "dFdx", "ddy_coarse": "dFdy", "ddx_fine": "dFdx", "ddy_fine": "dFdy"}
KINDS = {"float": "vec", "int": "ivec", "uint": "uvec", "bool": "bvec"}


def _words(text):
    text = re.sub(r'\b(float|int|uint|bool)([234])\b', lambda m: KINDS[m[1]] + m[2], text)
    text = re.sub(r'\b(\d+\.\d*(?:e[-+]?\d+)?|\d+e[-+]?\d+)f\b', r'\1', text)
    text = re.sub(r'\b(\w+)\.Sample\((\w+), ', r'texture(sampler2D(\1, \2), ', text)
    text = re.sub(r'\b(\w+)\.SampleLevel\((\w+), ', r'textureLod(sampler2D(\1, \2), ', text)
    return re.sub(r'\b(' + '|'.join(sorted(WORDS, key=len, reverse=True)) + r')\(', lambda m: WORDS[m[1]] + '(', text)


def to_glsl(text):
    """The same text when it isn't HLSL."""
    body = re.search(r'^void MainPs_inner\(\)\n\{\n.*?^\}', text, re.S | re.M)
    if "HLSL reflection" not in text or not body:
        return text
    head, out = text[:body.start()], []
    block = re.search(r'^cbuffer (\w+) : [^\n]*\n\{\n(.*?)^\};', head, re.S | re.M)
    names = {}
    if block:
        for kind, name in re.findall(r'^\s*(\w+) (\w+) : packoffset', block[2], re.M):
            owner = re.match(re.escape(block[1]) + r'\d*(?=_)', name)
            if owner:
                names[name] = (kind, owner[0], name[owner.end() + 1:])
        out += ["struct Block", "{", *(f"    {_words(kind)} {short};" for kind, _, short in names.values()), "};"]
        out += [f"uniform Block {owner};" for owner in {owner for _, owner, _ in names.values()}]
    out += [f"uniform texture2D {name};" for name in re.findall(r'^Texture2D<float4> (\w+) :', head, re.M)]
    out += [f"uniform sampler {name};" for name in re.findall(r'^SamplerState (\w+) :', head, re.M)]
    places = {name: ("in" if where == "TEXCOORD" else "out", number)
              for name, where, number in re.findall(r'^\s+\w+ (\w+) : (TEXCOORD|SV_Target)(\d+);', head, re.M)}
    for kind, name in re.findall(r'^static (\w+) (\w+);', head, re.M):
        way, number = places.get(name, (None, None))
        out.append(f"layout(location = {number}) {way} {_words(kind)} {name};" if way else f"{_words(kind)} {name};")
    for kind, name, count, values in re.findall(r'^static const (\w+) (\w+)\[(\d+)\] = \{ ?(.*?) ?\};', head, re.M):
        out.append(f"const {_words(kind)} {name}[{count}] = {_words(kind)}[]({_words(values)});")
    main = "\n".join(x for x in body[0].splitlines()[1:] if not re.fullmatch(r'\s*\[\w+(?:\(\d+\))?\]\s*', x))
    if names:
        main = re.sub(r'\b(' + '|'.join(map(re.escape, sorted(names, key=len, reverse=True))) + r')\b',
                      lambda m: "{1}.{2}".format(*names[m[1]]), main)
    return "\n".join([*out, "void main()", _words(main), ""])
