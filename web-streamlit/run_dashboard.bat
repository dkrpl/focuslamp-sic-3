@echo off
REM Menjalankan dashboard FocusLamp (Stage 3: cukup ini + Google Colab). Server FastAPI tidak dipakai.
cd /d "%~dp0"
if exist "..\.venv\Scripts\activate.bat" call "..\.venv\Scripts\activate.bat"
python -m streamlit run app.py --server.port 8501
pause
