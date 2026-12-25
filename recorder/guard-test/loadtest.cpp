// Loads the built hook in this small program instead of CS2. loadtest.exe <hook dll> -insecure
// Checks in memory that every file function of the hook and its libraries goes to the hook's guard.
#include <Windows.h>
#include <cstdio>
#include <cstring>
#include <initializer_list>
const char* kNames[] = { "CreateFileW","CreateFileA","CreateFile2","ReplaceFileW","CreateDirectoryW","CopyFileW","MoveFileExW","DeleteFileW","DeleteFileA",
	"SetFileInformationByHandle","CreateNamedPipeA","fopen","fopen_s","_wfopen","_wfopen_s","?_Fiopen@std@@YAPEAU_iobuf@@PEBDHH@Z","?_Fiopen@std@@YAPEAU_iobuf@@PEB_WHH@Z" };
int wmain(int c, wchar_t** v) {
	volatile void* keep[] = { (void*)LoadLibraryA, (void*)LoadLibraryExA, (void*)LoadLibraryExW }; (void)keep;
	HMODULE hook = LoadLibraryExW(v[1], 0, LOAD_WITH_ALTERED_SEARCH_PATH);
	if (!hook) { printf("not loaded: %lu\n", GetLastError()); return 9; }
	BYTE* h = (BYTE*)hook; auto nt = (IMAGE_NT_HEADERS*)(h + ((IMAGE_DOS_HEADER*)h)->e_lfanew); BYTE* end = h + nt->OptionalHeader.SizeOfImage; int open = 0, held = 0;
	for (const wchar_t* m : { L"AfxHookSource2.dll", L"OpenEXR-3_3.dll", L"OpenEXRCore-3_3.dll", L"IlmThread-3_3.dll", L"Iex-3_3.dll", L"Imath-3_1.dll" }) {
		BYTE* b = (BYTE*)GetModuleHandleW(m); if (!b) { printf("%ls isn't loaded\n", m); return 8; }
		auto n = (IMAGE_NT_HEADERS*)(b + ((IMAGE_DOS_HEADER*)b)->e_lfanew); auto d = (IMAGE_IMPORT_DESCRIPTOR*)(b + n->OptionalHeader.DataDirectory[1].VirtualAddress);
		for (; d->Name; ++d) { auto a = (IMAGE_THUNK_DATA*)(b + d->OriginalFirstThunk), f = (IMAGE_THUNK_DATA*)(b + d->FirstThunk);
			for (; a->u1.AddressOfData; ++a, ++f) { if (IMAGE_SNAP_BY_ORDINAL(a->u1.Ordinal)) continue; const char* s = ((IMAGE_IMPORT_BY_NAME*)(b + a->u1.AddressOfData))->Name;
				for (auto k : kNames) if (!strcmp(k, s)) { BYTE* to = (BYTE*)f->u1.Function; if (to >= h && to < end) ++held; else { ++open; printf("open: %ls %s\n", m, s); } } } } }
	printf("guarded %d, open %d\n", held, open); fflush(stdout); return open;
}
