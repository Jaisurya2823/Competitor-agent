@echo off
setlocal
set /p COMPANY="Company name (e.g. Notion): "
set /p DEPTH="Depth - quick/standard/deep [standard]: "
if "%DEPTH%"=="" set DEPTH=standard
echo.
echo Submitting analysis for: %COMPANY% (depth: %DEPTH%)
echo.
curl -s -X POST http://localhost:8000/api/v1/analyze ^
  -H "Content-Type: application/json" ^
  -d "{\"target_company\": \"%COMPANY%\", \"depth\": \"%DEPTH%\", \"query\": \"Full competitor analysis: pricing, features, SWOT, sentiment, market positioning\"}" | python -m json.tool
echo.
echo Check progress at: http://localhost:8000/docs
pause
