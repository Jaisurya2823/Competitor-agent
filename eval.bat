@echo off
setlocal
call venv\Scripts\activate.bat
set /p COMPANY="Company to evaluate [Notion]: "
if "%COMPANY%"=="" set COMPANY=Notion
python evals\eval_runner.py --company "%COMPANY%" --depth standard
pause
