@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0.."
if exist "%ROOT%\.venv\Scripts\python.exe" (
  set "PY=%ROOT%\.venv\Scripts\python.exe"
) else (
  set "PY=python"
)
"%PY%" -B "%ROOT%\tools\writing_pipeline.py" search --interactive %*
