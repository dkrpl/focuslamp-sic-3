@echo off
REM (TIDAK DIPAKAI di Stage 3) Server FastAPI terpisah, disimpan untuk Stage 4.
REM Stage 3 cukup menjalankan web-streamlit\run_dashboard.bat.
echo [INFO] Server FastAPI tidak dipakai di Stage 3. Untuk dashboard, jalankan web-streamlit\run_dashboard.bat
echo        Tekan Ctrl+C untuk batal, atau tombol apa saja untuk tetap menjalankan server (mode Stage 4).
pause
cd /d "%~dp0"
if exist "..\.venv\Scripts\activate.bat" call "..\.venv\Scripts\activate.bat"
if not exist ".env" (
  echo [!] File .env belum ada. Salin .env.example menjadi .env lalu isi dulu.
  pause
  exit /b 1
)
echo Dokumentasi API: http://127.0.0.1:8000/docs
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do echo IP laptop:%%a  -^> isi di Android: http://IP-itu:8000
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
