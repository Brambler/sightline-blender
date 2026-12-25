@echo off
cd /d "%~dp0"
"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -version [17.0,18.0) -property installationPath > vs.txt
set /p VS=<vs.txt
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul
cl /nologo /std:c++17 /EHsc /MD /O2 /W3 guardtest.cpp ..\src\AfxHookSource2\RecordingFolder.cpp /Fe:guardtest.exe
