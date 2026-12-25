@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
  echo Start Docker Desktop and wait until the engine is ready.
  pause
  exit /b 1
)
if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
  "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" init_env.py || goto error
) else (
  py -3.12 init_env.py || goto error
)
if not exist .env goto error
docker compose up -d --build || goto error
for /l %%n in (1,1,90) do (
  curl.exe -fsS --noproxy "*" http://127.0.0.1:8512/api/me >nul 2>&1 && goto ready
  timeout /t 2 /nobreak >nul
)
:error
echo Check Docker Desktop, Python 3.12 and port 8512. See README.md.
pause
exit /b 1
:ready
start "" "http://127.0.0.1:8512"

