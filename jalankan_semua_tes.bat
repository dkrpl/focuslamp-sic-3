@echo off
REM Menjalankan seluruh pengujian otomatis Python FocusLamp
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
echo.
echo === 1/3 Backend: layanan inti, API, database SQLite + Firebase, jembatan Android ===
python -m pytest -q backend-fastapi\tests
echo.
echo === 2/3 Dashboard Streamlit ===
python -m pytest -q web-streamlit\tests
echo.
echo === 3/3 Pipeline ML (perekam, split per take, training, ekspor Edge Impulse) ===
python -m pytest -q ml\tests
echo.
pause
