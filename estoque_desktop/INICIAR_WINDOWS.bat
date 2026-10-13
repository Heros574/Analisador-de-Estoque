@echo off
chcp 65001 > nul
setlocal ENABLEEXTENSIONS

rem Define local do Python. Se necessário, ajuste PYTHON_EXE abaixo.
set PYTHON_EXE=python

rem Garante UTF-8
set PYTHONUTF8=1

rem Diretório do aplicativo
cd /d "%~dp0"

echo =========================================
echo  GESTAO DE ESTOQUE - INICIO DO APP
echo =========================================
echo.
echo Abrindo a interface gráfica...
echo (O primeiro carregamento pode demorar)
echo.

%PYTHON_EXE% app\main.py
if errorlevel 1 (
  echo.
  echo Ocorreu um erro ao iniciar o aplicativo.
  pause
)

endlocal
