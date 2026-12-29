@echo off
rem build.cmd <SourceMVM's source with tools\map-data-tool.patch> <new folder>, then <new folder>\made_up.exe
setlocal
set "SRC=%~f1"
set "OUT=%~f2"
set "HERE=%~dp0"
mkdir "%OUT%" || exit /b 1
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
cd /d "%SRC%\AfxHookSource2" || exit /b 1
set D=..\Deps\release
set FLAGS=/nologo /c /O2 /MT /MP3 /fsanitize=address /Zi /Fd"%OUT%\x.pdb" /DNDEBUG /DWIN32 /D_WINDOWS /DZSTD_DISABLE_ASM=1 /DZSTD_NO_TRACE=1 /DZSTD_MULTITHREAD_SUPPORT_DEFAULT=0 /Fo"%OUT%\\"
cl %FLAGS% %D%\lz4\lz4.c %D%\zstd\lib\common\entropy_common.c %D%\zstd\lib\common\error_private.c %D%\zstd\lib\common\fse_decompress.c %D%\zstd\lib\common\xxhash.c %D%\zstd\lib\common\zstd_common.c %D%\zstd\lib\decompress\huf_decompress.c %D%\zstd\lib\decompress\zstd_ddict.c %D%\zstd\lib\decompress\zstd_decompress.c %D%\zstd\lib\decompress\zstd_decompress_block.c || exit /b 1
cl %FLAGS% /EHsc /GR /std:c++17 /IFilmmaker\MapData %D%\meshoptimizer\indexcodec.cpp %D%\meshoptimizer\vertexcodec.cpp %D%\meshoptimizer\vertexfilter.cpp "%HERE%made_up.cpp" || exit /b 1
link /nologo /SUBSYSTEM:CONSOLE /OUT:"%OUT%\made_up.exe" "%OUT%\*.obj" bcrypt.lib gdiplus.lib cabinet.lib kernel32.lib user32.lib advapi32.lib ole32.lib || exit /b 1
