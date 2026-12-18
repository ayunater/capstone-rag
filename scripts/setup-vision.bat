@echo off
REM One-time setup for the page-image retriever (ColSmol-500M + 256M).
REM Run from anywhere; the script finds the project root from its own path.
REM Downloads about 1.4 GB of weights plus about 1.3 GB of Python packages.

setlocal EnableExtensions
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv\Scripts\python.exe not found.
    echo Run this from the capstone-rag project that already has the text pipeline.
    goto fail
)

set "PY=.venv\Scripts\python.exe"

echo.
echo [1/6] Upgrading pip
"%PY%" -m pip install --upgrade pip
if errorlevel 1 goto fail

echo.
echo [2/6] Installing CPU-only torch
"%PY%" -m pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
if errorlevel 1 (
    echo CPU index failed; trying the default index instead.
    "%PY%" -m pip install torch torchvision
    if errorlevel 1 goto fail
)

echo.
echo [3/6] Installing Sentence Transformers with image support and peft
"%PY%" -m pip install "sentence-transformers[image]>=6.0" peft
if errorlevel 1 goto fail

echo.
echo [4/6] Downloading ColSmol weights (500M and 256M)
"%PY%" -c "from huggingface_hub import snapshot_download as d; [d(r) for r in ('vidore/ColSmolVLM-Instruct-500M-base','vidore/colSmol-500M','vidore/ColSmolVLM-Instruct-256M-base','vidore/colSmol-256M')]"
if errorlevel 1 goto fail

echo.
echo [5/6] Checking the imports
"%PY%" -c "import torch, sentence_transformers; print('torch', torch.__version__, 'cuda', torch.cuda.is_available()); print('sentence-transformers', sentence_transformers.__version__)"
if errorlevel 1 goto fail

echo.
echo [6/6] Smoke test on one real page (CPU, may take a minute)
"%PY%" "scripts\smoke_vision.py" --both
if errorlevel 1 goto fail

echo.
echo Setup complete. Model cache: %USERPROFILE%\.cache\huggingface\hub
if /i not "%~1"=="--no-pause" pause
exit /b 0

:fail
echo.
echo Setup FAILED. The message above says which step stopped.
if /i not "%~1"=="--no-pause" pause
exit /b 1
