@echo off
call venv\Scripts\activate.bat
echo Running unit tests...
pytest tests\unit\ -v
pause
