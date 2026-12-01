@echo off
chcp 65001 >nul
setlocal
title Cargar la base OTC_RH en SQL Server
cd /d "%~dp0"

echo.
echo  =========================================================
echo   Carga del modelo estrella de RH (OT Consulting)
echo  =========================================================
echo.
echo  Si instalaste SQL Server Express en esta compu, solo presiona Enter
echo  en las dos preguntas. Si la materia les dio un servidor, escribe sus datos.
echo.

set "SERVIDOR="
set /p "SERVIDOR=  Servidor  [Enter = localhost\SQLEXPRESS]: "
if "%SERVIDOR%"=="" set "SERVIDOR=localhost\SQLEXPRESS"

set "USUARIO="
set /p "USUARIO=  Usuario SQL  [Enter = entrar con Windows]: "
if "%USUARIO%"=="" goto windows
set "CLAVE="
set /p "CLAVE=  Contraseña: "
set "AUTH=-U %USUARIO% -P %CLAVE%"
goto seguir
:windows
set "AUTH=-E"
:seguir

set "BASE=OTC_RH"

where sqlcmd >nul 2>nul
if errorlevel 1 goto sinsqlcmd

echo.
echo  [1/3] Creando la base %BASE% en %SERVIDOR% (si ya existe, se usa la misma)...
sqlcmd -S "%SERVIDOR%" %AUTH% -C -b -Q "IF DB_ID('%BASE%') IS NULL CREATE DATABASE [%BASE%]"
if errorlevel 1 goto errorconexion

echo  [2/3] Cargando las 19 tablas (tarda menos de un minuto)...
sqlcmd -S "%SERVIDOR%" %AUTH% -C -b -d %BASE% -f 65001 -i "%~dp0estrella_sqlserver.sql" -o "%~dp0resultado_carga.txt"
if errorlevel 1 goto errorcarga

echo  [3/3] Revisando que todo quedó:
echo.
sqlcmd -S "%SERVIDOR%" %AUTH% -C -d %BASE% -W -f 65001 -Q "SET NOCOUNT ON; SELECT t.name AS tabla, SUM(p.rows) AS filas FROM sys.tables t JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0,1) GROUP BY t.name ORDER BY t.name; SELECT SUM(activo_cierre_mes) AS activos_al_corte, SUM(en_banca) AS en_banca FROM fact_plantilla_mensual WHERE es_corte = 1;"
echo.
echo  =========================================================
echo   LISTO. Deben salir 19 tablas, activos_al_corte = 73 y en_banca = 43.
echo   En Power BI usa:  Servidor = %SERVIDOR%   Base de datos = %BASE%
echo  =========================================================
echo.
pause
exit /b 0

:sinsqlcmd
echo.
echo  No encontré el programa "sqlcmd" en esta compu.
echo  No pasa nada: carga la base con SSMS (LEEME, paso 2, «Plan B con SSMS»).
echo.
pause
exit /b 1

:errorconexion
echo.
echo  No me pude conectar a "%SERVIDOR%".
echo  Revisa: 1) que SQL Server Express esté instalado,
echo          2) que el nombre del servidor sea el correcto (en SSMS aparece al conectar),
echo          3) si es el servidor de la materia, usuario y contraseña.
echo  Detalles en LEEME, sección «Si algo falla».
echo.
pause
exit /b 1

:errorcarga
echo.
echo  La conexión funcionó pero la carga marcó un error.
echo  Abre el archivo resultado_carga.txt (en esta carpeta) para ver cuál fue,
echo  o carga la base con SSMS (LEEME, paso 2, «Plan B con SSMS»).
echo.
pause
exit /b 1
