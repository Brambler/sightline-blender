// Made-up map data against the map tool's readers: build.cmd builds it with AddressSanitizer. Prints what each reader said; ends with 0 only if all refused
// what they had to and none wrote or read outside its memory (AddressSanitizer ends the program at that).
#include "MapDataIo.cpp"
#include "MapMeshes.cpp"
#include <cstdio>
using namespace Filmmaker::MapData;

static void Put(std::vector<uint8_t> &b, size_t at, uint32_t v) { memcpy(b.data() + at, &v, 4); }

static bool Buffer(uint32_t count, uint32_t stride, uint32_t size, bool vertex) {
    std::vector<uint8_t> b(24 + size, vertex ? 0x41 : 0);
    Put(b, 0, count); Put(b, 4, stride); Put(b, 8, 0); Put(b, 12, 0); Put(b, 16, 8); Put(b, 20, size);
    b[24] = vertex ? 0xa0 : 0xe1;
    try { ReadBinaryBuffer(b, 0, vertex); } catch (const std::exception &e) { printf("%s %u x %u: %s\n", vertex ? "vertices" : "indices", count, stride, e.what()); return true; }
    return false;
}

static bool Nested(uint8_t type, int32_t length, size_t deep) {
    std::vector<uint8_t> types(deep, type);
    types.push_back(KV_NULL);
    std::vector<int32_t> lengths(deep + 1, length);
    Context ctx;
    ctx.version = 5;
    ctx.types = Span{types.data(), types.size()};
    ctx.buffer.b4 = Span{reinterpret_cast<const uint8_t *>(lengths.data()), lengths.size() * 4};
    try { const auto [t, f] = ReadType(ctx); ReadValue(ctx, t, f); } catch (const std::exception &e) { printf("%zu lists of %d: %s\n", deep, length, e.what()); return true; }
    return false;
}

int main() {
    bool ok = true;
    // A size of 0 is left out: nothing is unpacked then, and every later read looks at the buffer's end first.
    for (uint32_t stride : {1u, 3u, 255u, 257u, 260u, 512u, 1024u, 0x3FFFFFFu}) ok &= Buffer(64, stride, 60, true);
    for (uint32_t stride : {1u, 3u, 8u, 1024u}) ok &= Buffer(300, stride, 200, false);
    ok &= Buffer(301, 4, 400, false) && Buffer(0xFFFFFFFFu, 4, 400, false);
    ok &= Nested(KV_ARRAY, 1, 1000000) && Nested(KV_ARRAY_TYPED, 0x7FFFFFFF, 1);
    ok &= !Nested(KV_ARRAY, 1, 150);        // as deep as that is fine
    puts(ok ? "all refused" : "FAILED");
    return !ok;
}
