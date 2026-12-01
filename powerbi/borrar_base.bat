@echo off
chcp 65001 >nul
title Borrar la base OTC_RH
echo.
echo  Esto BORRA la base OTC_RH de esta compu (úsalo al terminar, cuando ya publicaste).
echo.
set "SERVIDOR="
set /p "SERVIDOR=  Servidor  [Enter = localhost\SQLEXPRESS]: "
if "%SERVIDOR%"=="" set "SERVIDOR=localhost\SQLEXPRESS"
set "OK="
set /p "OK=  Escribe BORRAR para confirmar: "
if /i not "%OK%"=="BORRAR" (echo  Cancelado. & pause & exit /b 0)
sqlcmd -S "%SERVIDOR%" -E -C -Q "IF DB_ID('OTC_RH') IS NOT NULL BEGIN ALTER DATABASE [OTC_RH] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [OTC_RH]; END"
if errorlevel 1 (echo  No se pudo borrar. Hazlo en SSMS: clic derecho en OTC_RH, Eliminar.) else (echo  Base OTC_RH borrada.)
pause
