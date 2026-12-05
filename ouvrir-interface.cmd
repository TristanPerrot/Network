@echo off
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo Installez les dependances en suivant le README du projet.
    pause
    exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0interface.py"
