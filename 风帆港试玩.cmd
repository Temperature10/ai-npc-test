@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || goto fail
)
if not exist ".venv\harbor-deps.ready" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
  type nul > ".venv\harbor-deps.ready"
)
".venv\Scripts\python.exe" -X utf8 -B -m scripts.harbor.play %*
if errorlevel 1 goto fail
popd
exit /b 0
:fail
echo Harbor startup failed. Check the messages above.
popd
if "%~1"=="" pause
exit /b 1
