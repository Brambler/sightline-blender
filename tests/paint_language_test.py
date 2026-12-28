"""A weapon's paint shader reads the same from HLSL as from GLSL: python tests/paint_language_test.py. The two below are made up, in the way SPIRV-Cross prints them."""
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "addon" / p) for p in ("worker", "sourcemvm/Python/blender")]
import blender_take_skins as skins  # noqa: E402
from blender_take_hlsl import to_glsl  # noqa: E402

HLSL = """
// SPIR-V source, HLSL reflection with SPIRV-Cross by KhronosGroup
cbuffer _Globals_ : register(b0, space1)
{
    int _Globals_1_g_bShine : packoffset(c0);
    float _Globals_1_g_flWear : packoffset(c0.y);
    float3 _Globals_1_g_vTint : packoffset(c1);
};

Texture2D<float4> g_tPattern : register(t38, space1);
SamplerState g_sTrilinearWrap : register(s23, space1);

static const float2 _9[2] = { float2(0.25f, 0.5f), float2(1.0f, 2.0f) };
static float4 input_1;
static float4 output_0;

struct PS_INPUT
{
    float4 input_1 : TEXCOORD1;
};

struct PS_OUTPUT
{
    float4 output_0 : SV_Target0;
};

void MainPs_inner()
{
    float4 _5 = g_tPattern.Sample(g_sTrilinearWrap, input_1.xy);
    float3 _6 = lerp(_5.xyz, _Globals_1_g_vTint, _Globals_1_g_flWear.xxx) * 0.5f.xxx;
    [flatten]
    if (_Globals_1_g_bShine != 0)
    {
        _6 = saturate(_6 + frac(1.25f).xxx);
    }
    output_0 = float4(_6, _9[1].y * _5.w);
}

PS_OUTPUT MainPs(PS_INPUT stage_input)
{
    input_1 = stage_input.input_1;
    MainPs_inner();
}
"""
GLSL = """
struct _1
{
    int g_bShine;
    float g_flWear;
    vec3 g_vTint;
};
layout(set = 1) uniform _1 _Globals_;
layout(set = 1, binding = 38) uniform texture2D g_tPattern;
layout(set = 1, binding = 23) uniform sampler g_sTrilinearWrap;
const vec2 _9[2] = vec2[](vec2(0.25, 0.5), vec2(1.0, 2.0));
layout(location = 1) in vec4 input_1;
layout(location = 0) out vec4 output_0;
void main()
{
    vec4 _5 = texture(sampler2D(g_tPattern, g_sTrilinearWrap), input_1.xy);
    vec3 _6 = mix(_5.xyz, _Globals_.g_vTint, vec3(_Globals_.g_flWear)) * vec3(0.5);
    if (_Globals_.g_bShine != 0)
    {
        _6 = clamp(_6 + vec3(fract(1.25)), vec3(0.0), vec3(1.0));
    }
    output_0 = vec4(_6, _9[1].y * _5.w);
}
"""


class Values(dict):
    def get(self, name):
        return self[name]


def run(source, shine):
    rng = np.random.default_rng(1)
    program = skins.Program(source)
    assert program.inputs == {"input_1": (1, "vec4")} and program.outputs == {"output_0": (0, "vec4")}, (program.inputs, program.outputs)
    scope = {"g_tPattern": skins.Texture(rng.random((8, 8, 4))), "g_sTrilinearWrap": ("wrap", "wrap"), "input_1": rng.random((16, 4))}
    return np.asarray(program.run(scope, 16, Values(g_bShine=shine, g_flWear=0.3, g_vTint=np.array([1.0, 0.5, 0.0])), 4)["output_0"])


for shine in (0, 1):
    a, b = run(to_glsl(HLSL), shine), run(GLSL, shine)
    assert a.shape == (16, 4) and np.allclose(a, b, atol=1e-6), (shine, a[0], b[0])
assert to_glsl(GLSL) == GLSL, "GLSL stays as it is"
try:
    skins.Program(to_glsl(HLSL.replace("g_tPattern.Sample(", "g_tPattern.Gather(")))
    raise SystemExit("an unknown call must be refused")
except skins.Unsupported:
    pass
print("paint_language: all passed")
