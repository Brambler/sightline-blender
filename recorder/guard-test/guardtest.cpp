// The hook's folder guard on its own. guardtest.exe <folder it may write in> <folder it may not>
// With no valid SIGHTLINE_RECORDING_DIR every write has to fail; prints what differs from expected.
#include "../src/AfxHookSource2/RecordingFolder.h"
#include <Windows.h>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
namespace fs = std::filesystem;
int bad = 0, n = 0;
void is(const char* what, bool got, bool want) { ++n; if (got != want) { ++bad; printf("WRONG %s: %d\n", what, got); } }
bool stream(const fs::path& p) { std::ofstream f(p, std::ios::binary); f << "x"; f.close(); return f.good(); }
bool file(const fs::path& p, DWORD acc = GENERIC_WRITE, DWORD how = CREATE_ALWAYS) {
	HANDLE h = CreateFileW(p.c_str(), acc, 0, 0, how, 0, 0); if (h == INVALID_HANDLE_VALUE) return false; CloseHandle(h); return true; }
bool cfile(const fs::path& p, const char* m) { FILE* f = fopen(p.string().c_str(), m); if (f) fclose(f); return f != 0; }
bool cfiles(const fs::path& p, const wchar_t* m) { FILE* f = 0; _wfopen_s(&f, p.c_str(), m); if (f) fclose(f); return f != 0; }
int wmain(int c, wchar_t** v) {
	const fs::path in = v[1], out = v[2]; const bool ok = RecordingFolder::Ready(); std::error_code e;
	const bool want = c > 3 && !wcscmp(v[3], L"ok");
	is("ready", ok, want);
	is("stream in", stream(in / "a.txt"), ok); is("stream out", stream(out / "a.txt"), false);
	is("wide name in", stream(in / L"\x65e5\x672c \x00e9.txt"), ok);
	is("file in", file(in / "b.txt"), ok); is("file out", file(out / "b.txt"), false);
	is("write existing out", file(out / "keep.txt", GENERIC_WRITE, OPEN_EXISTING), false);
	is("delete access out", file(out / "keep.txt", DELETE, OPEN_EXISTING), false);
	is("read out", file(out / "keep.txt", GENERIC_READ, OPEN_EXISTING), true);
	is("fopen w in", cfile(in / "c.txt", "wb"), ok); is("fopen w out", cfile(out / "c.txt", "wb"), false);
	is("fopen r+ out", cfile(out / "keep.txt", "r+b"), false); is("fopen r out", cfile(out / "keep.txt", "rb"), true);
	is("fopen_s a out", cfiles(out / "keep.txt", L"ab"), false); is("fopen_s a in", cfiles(in / "c.txt", L"ab"), ok);
	is("relative", stream(L"relative.txt"), false);
	is("dots", stream(in / ".." / out.filename() / "d.txt"), false);
	is("dots kept", file(fs::path(L"\\\\?\\" + (in / "..").wstring() + L"\\" + out.filename().wstring() + L"\\d.txt")), false);
	is("long form in", file(fs::path(L"\\\\?\\" + (in / "l.txt").wstring())), ok);
	is("sister folder", file(fs::path(in.wstring() + L"-other") / "d.txt"), false);
	fs::create_directories(in / "x" / "y" / "z", e); is("folders in", fs::exists(in / "x" / "y" / "z"), ok); is("folders out", fs::create_directories(out / "x" / "y", e), false);
	SetLastError(0); CreateDirectoryW(out.c_str(), 0); is("existing folder answers so", GetLastError() == ERROR_ALREADY_EXISTS, true);
	is("copy in", CopyFileW((out / "keep.txt").c_str(), (in / "copy.txt").c_str(), FALSE), ok);
	is("copy out", CopyFileW((out / "keep.txt").c_str(), (out / "copy.txt").c_str(), FALSE), false);
	e.clear(); fs::rename(in / "copy.txt", in / "moved.txt", e); is("move in", !e, ok);
	e.clear(); fs::rename(in / "moved.txt", out / "moved.txt", e); is("move out", !e, false);
	e.clear(); fs::rename(out / "keep.txt", in / "taken.txt", e); is("move from out", !e, false);
	e.clear(); is("remove out", fs::remove(out / "keep.txt", e), false);
	e.clear(); is("remove in", fs::remove(in / "moved.txt", e), ok);
	is("DeleteFile out", DeleteFileW((out / "keep.txt").c_str()), false);
	is("through a junction", stream(in / "junction" / "j.txt"), false); is("folder through a junction", fs::create_directory(in / "junction" / "k", e), false);
	is("deeper through a junction", stream(in / "junction" / "nothing" / "j.txt"), false);
	const auto file2 = [](const fs::path& p, DWORD acc, DWORD how) { HANDLE h = CreateFile2(p.c_str(), acc, 0, how, 0); if (h == INVALID_HANDLE_VALUE) return false; CloseHandle(h); return true; };
	is("CreateFile2 in", file2(in / "r1.txt", GENERIC_WRITE, CREATE_ALWAYS) && file2(in / "r2.txt", GENERIC_WRITE, CREATE_ALWAYS), ok);
	is("CreateFile2 out", file2(out / "e.txt", GENERIC_WRITE, CREATE_ALWAYS), false); is("CreateFile2 read out", file2(out / "keep.txt", GENERIC_READ, OPEN_EXISTING), true);
	is("replace out", ReplaceFileW((out / "keep.txt").c_str(), (in / "r1.txt").c_str(), 0, 0, 0, 0), false);
	is("back up out", ReplaceFileW((in / "r1.txt").c_str(), (in / "r2.txt").c_str(), (out / "b.bak").c_str(), 0, 0, 0), false);
	is("replace in", ReplaceFileW((in / "r1.txt").c_str(), (in / "r2.txt").c_str(), 0, 0, 0, 0), ok);
	is("pipe", CreateNamedPipeA("\\\\.\\pipe\\guardtest", PIPE_ACCESS_INBOUND, 0, 1, 99, 99, 0, 0) != INVALID_HANDLE_VALUE, false);
	const ULONGLONG t = GetTickCount64(); is("other computer", file(L"\\\\192.0.2.1\\share\\f.txt", GENERIC_READ, OPEN_EXISTING), false);
	is("other computer, long form", file(L"\\\\?\\UNC\\192.0.2.1\\share\\f.txt", GENERIC_READ, OPEN_EXISTING), false);
	is("answered at once", GetTickCount64() - t < 500, true); is("NUL", file(L"NUL", GENERIC_WRITE, OPEN_EXISTING), true);
	if (ok) { RecordingFolder::WriteReport(); wchar_t a[999]; GetEnvironmentVariableW(L"APPDATA", a, 999); is("APPDATA", fs::equivalent(a, in, e), true);
		is("_wgetenv", fs::equivalent(_wgetenv(L"APPDATA"), in, e), true); is("report", fs::exists(in / "hook.json"), true); }
	printf("%s: %d checks, %d wrong\n", ok ? "folder accepted" : "no folder", n, bad); return bad;
}
