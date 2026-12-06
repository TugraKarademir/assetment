@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
title Cevap puanlama
cd /d "%~dp0"
set PYTHONUTF8=1

echo.
echo  CEVAP PUANLAMA hazirlaniyor.
echo  Ilk seferde dil modeli indirilir: 10-30 dakika surebilir. Bu pencereyi KAPATMAYIN.
echo.

rem ------------------------------------------------------------ 1/4 Ollama: dil modeli programi
set "OLL=%LOCALAPPDATA%\Programs\Ollama"
if exist "%OLL%\ollama.exe" set "PATH=%OLL%;%PATH%"
where ollama >nul 2>nul
if errorlevel 1 (
  echo [1/4] Dil modeli programi Ollama kuruluyor...
  winget install -e --id Ollama.Ollama --silent --accept-source-agreements --accept-package-agreements
  if not exist "%OLL%\ollama.exe" (
    echo       winget ile kurulamadi, kurulum dosyasi indiriliyor...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing https://ollama.com/download/OllamaSetup.exe -OutFile $env:TEMP\OllamaSetup.exe"
    "%TEMP%\OllamaSetup.exe" /VERYSILENT /NORESTART /SUPPRESSMSGBOXES
  )
  set "PATH=%OLL%;!PATH!"
)
where ollama >nul 2>nul
if errorlevel 1 goto hata_ollama
echo [1/4] Ollama kurulu.

rem Ollama calismiyorsa baslat ve hazir olmasini bekle
call :ollama_up
if errorlevel 1 (
  start "" /min ollama serve
  for /L %%i in (1,1,45) do (
    call :ollama_up
    if not errorlevel 1 goto ollama_ok
    timeout /t 2 >nul
  )
  goto hata_ollama
)
:ollama_ok

rem ------------------------------------------------------------ 2/4 Model: bellege gore secilir
ollama list | findstr /i /c:"ctx8k" >nul
if errorlevel 1 (
  set RAM=8
  for /f %%g in ('powershell -NoProfile -Command "[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB)"') do set RAM=%%g
  set MODEL=qwen2.5:7b
  if !RAM! LSS 12 set MODEL=qwen2.5:3b
  set "CTXNAME=!MODEL::=-!-ctx8k"
  echo [2/4] Bellek: !RAM! GB. Model indiriliyor: !MODEL! ...
  ollama pull !MODEL!
  if errorlevel 1 goto hata_model
  > "%TEMP%\puanlama_modelfile" echo FROM !MODEL!
  >> "%TEMP%\puanlama_modelfile" echo PARAMETER num_ctx 8192
  ollama create !CTXNAME! -f "%TEMP%\puanlama_modelfile"
  if errorlevel 1 goto hata_model
)
echo [2/4] Model hazir.

rem ------------------------------------------------------------ 3/4 Python ortami
where uv >nul 2>nul
if errorlevel 1 (
  echo [3/4] uv kuruluyor...
  powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  set "PATH=%USERPROFILE%\.local\bin;!PATH!"
)
where uv >nul 2>nul
if errorlevel 1 goto hata_uv
echo [3/4] Python ortami hazirlaniyor...
uv sync --extra ui --extra spelling
if errorlevel 1 goto hata

rem ------------------------------------------------------------ 4/4 Ekran
echo [4/4] Puanlama ekrani aciliyor: http://127.0.0.1:8501
echo  Kapatmak icin bu pencereyi kapatin.
uv run scoring basit --open
goto son

:ollama_up
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:11434/api/version -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
exit /b %errorlevel%

:hata_ollama
echo.
echo HATA: Ollama kurulamadi ya da baslatilamadi.
echo https://ollama.com/download/windows adresinden elle kurup bu dosyayi yeniden calistirin.
pause
exit /b 1

:hata_model
echo.
echo HATA: Model indirilemedi. Internet baglantisini kontrol edip bu dosyayi yeniden calistirin.
pause
exit /b 1

:hata_uv
echo.
echo HATA: uv kurulamadi. https://docs.astral.sh/uv/ adresinden elle kurup bu dosyayi yeniden calistirin.
pause
exit /b 1

:hata
echo.
echo HATA: kurulum tamamlanamadi. Yukaridaki mesaji kaydedip gonderin.
pause
exit /b 1

:son
endlocal
