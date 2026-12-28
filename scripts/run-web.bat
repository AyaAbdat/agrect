@echo off
rem Start only the AGRECT web app (dependencies already installed).
cd /d "%~dp0..\frontend"
npm run dev
