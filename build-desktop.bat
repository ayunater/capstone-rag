@echo off
REM Builds dist\capstone-rag\capstone-rag.exe  (run from this folder)
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=py")

call npm --version >nul 2>nul
if errorlevel 1 (
  echo npm was not found. Install Node.js, then run: cd web ^&^& npm install ^&^& npm run build
  goto :err
)
pushd web
if not exist node_modules (
  call npm install
  if errorlevel 1 (popd & goto :err)
)
call npm run build
if errorlevel 1 (popd & goto :err)
popd

"%PY%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :err
"%PY%" -m PyInstaller --noconfirm capstone-rag.spec
if errorlevel 1 goto :err

echo.
echo Done. Your app: dist\capstone-rag\capstone-rag.exe
pause
exit /b 0
:err
echo Build failed - see the messages above.
pause
exit /b 1
