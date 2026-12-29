@echo off
rem Builds addon\tools\MapDataTool.exe: map-data-tool.cmd <SourceMVM's source at 75cbf8d, with map-data-tool.patch> <new folder>
rem Visual Studio 2022's compiler, Microsoft's runtime inside (/MT), nothing of this PC in the program (/Brepro, no debug path).
setlocal
set "SRC=%~f1"
set "OUT=%~f2"
if exist "%OUT%" (echo %OUT% is there already & exit /b 1)
mkdir "%OUT%"
call "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
cd /d "%SRC%\AfxHookSource2" || exit /b 1
set D=..\Deps\release
set M=Filmmaker\MapData
set FLAGS=/nologo /c /O2 /MT /MP3 /DNDEBUG /DWIN32 /D_WINDOWS /DZSTD_DISABLE_ASM=1 /DZSTD_NO_TRACE=1 /DZSTD_MULTITHREAD_SUPPORT_DEFAULT=0 /Brepro /d1trimfile:"%SRC%\\" /Fo"%OUT%\\"
cl %FLAGS% %D%\lz4\lz4.c %D%\zstd\lib\common\entropy_common.c %D%\zstd\lib\common\error_private.c %D%\zstd\lib\common\fse_decompress.c %D%\zstd\lib\common\xxhash.c %D%\zstd\lib\common\zstd_common.c %D%\zstd\lib\decompress\huf_decompress.c %D%\zstd\lib\decompress\zstd_ddict.c %D%\zstd\lib\decompress\zstd_decompress.c %D%\zstd\lib\decompress\zstd_decompress_block.c || exit /b 1
cl %FLAGS% /EHsc /GR /std:c++17 %D%\meshoptimizer\indexcodec.cpp %D%\meshoptimizer\vertexcodec.cpp %D%\meshoptimizer\vertexfilter.cpp Filmmaker\Platform\JsonBuilder.cpp Filmmaker\Platform\JsonParser.cpp %M%\MapCacheCodec.cpp %M%\MapDataIo.cpp %M%\MapEntities.cpp %M%\MapCasters.cpp %M%\MapExtract.cpp %M%\MapLightmap.cpp %M%\MapMeshes.cpp %M%\MapTextures.cpp %M%\MapPhysics.cpp %M%\MapSceneEntities.cpp %M%\MapSources.cpp ..\Automation\tools\map-data-tool.cpp || exit /b 1
link /nologo /Brepro /SUBSYSTEM:CONSOLE /OUT:"%OUT%\MapDataTool.exe" "%OUT%\*.obj" bcrypt.lib gdiplus.lib cabinet.lib kernel32.lib user32.lib advapi32.lib ole32.lib || exit /b 1
del "%OUT%\*.obj"
