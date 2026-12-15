@echo off
setlocal
REM Build GUI + CLI. Run on Windows with Python 3.12.
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean swcheck.spec
python -m PyInstaller --noconfirm --clean swcheck_cli.spec

echo.
echo GUI: dist\SWCHECK\SWCHECK.exe
echo CLI: dist\SWCHECK-CLI\SWCHECK-CLI.exe
endlocal
