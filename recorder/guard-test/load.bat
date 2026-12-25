@echo off
cd /d "%~dp0"
set /p VS=<vs.txt
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul
cl /nologo /std:c++17 /EHsc /MD /O2 /W3 loadtest.cpp /Fe:loadtest.exe
