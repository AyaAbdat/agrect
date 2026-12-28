@echo off
rem Start AGRECT locally: database (Docker), API on :8000, web app on :5173.
rem Docker Desktop must be running. Double-click this file or run it from the repo.
cd /d "%~dp0.."
echo [1/4] Starting the database...
docker compose up -d db
if errorlevel 1 (
  echo Docker is not running. Start Docker Desktop, then run this file again.
  pause
  exit /b 1
)
timeout /t 5 /nobreak >nul
echo [2/4] Migrating and seeding...
pushd backend
call uv sync
call uv run alembic upgrade head
call uv run python -m app.seed
call uv run python -c "from app.modules.catalog.loader import load_catalog; load_catalog()"
popd
echo [3/4] Starting the API and the web app in two windows...
start "AGRECT API" cmd /k "cd /d %~dp0..\backend && uv run uvicorn app.main:app --reload --port 8000"
start "AGRECT web" cmd /k "cd /d %~dp0..\frontend && npm install && npm run dev"
echo [4/4] Opening http://localhost:5173 in 20 seconds...
timeout /t 20 /nobreak >nul
start "" http://localhost:5173
echo Done. Close the two AGRECT windows to stop.
pause
