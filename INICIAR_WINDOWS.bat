@echo off
chcp 65001 > nul
setlocal ENABLEEXTENSIONS

rem Define local do Python. Se necessario, ajuste PYTHON_EXE abaixo.
set PYTHON_EXE=python

rem Garante UTF-8 e compositor Direct3D11 fluido para o QtWebEngine
set PYTHONUTF8=1
set QSG_RHI_BACKEND=d3d11
set QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu --disable-gpu-compositing --disable-smooth-scrolling --disable-software-rasterizer --num-raster-threads=4 --disable-extensions --disable-background-networking --log-level=3

rem Diretorio do aplicativo (raiz do repositorio)
cd /d "%~dp0"

rem Torna o pacote src/gestao_estoque importavel
set PYTHONPATH=%~dp0src

echo =========================================
echo  GESTAO DE ESTOQUE - INICIO DO APP
echo =========================================
echo.
echo Abrindo a interface grafica...
echo (O primeiro carregamento pode demorar)
echo.

%PYTHON_EXE% -m gestao_estoque.main %*
if errorlevel 1 (
  echo.
  echo Ocorreu um erro ao iniciar o aplicativo.
  pause
)

endlocal
