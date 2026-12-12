@echo off
setlocal EnableExtensions EnableDelayedExpansion

title UniTrack - Local Runner
cd /d "%~dp0"
set "ROOT=%CD%"

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "PYTHON_CMD=python"
where python >nul 2>&1
if errorlevel 1 (
    where py >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python 3 is not available in PATH.
        pause
        exit /b 1
    )
    set "PYTHON_CMD=py -3"
)

set "PG_HOST=127.0.0.1"
set "PG_PORT=5432"
if not defined PG_USER set "PG_USER=postgres"
if not defined PG_PASSWORD set "PG_PASSWORD=postgres"

set "PG_RUNNING=0"
powershell -NoProfile -Command "$c=New-Object Net.Sockets.TcpClient; try { $c.Connect('%PG_HOST%', %PG_PORT%); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
if not errorlevel 1 set "PG_RUNNING=1"

echo ============================================================
echo  UniTrack - starting all services locally
echo ============================================================
if "%PG_RUNNING%"=="1" (
    echo  PostgreSQL detected on %PG_HOST%:%PG_PORT%
) else (
    echo  PostgreSQL not detected - using SQLite fallback
)
echo.

set "FAILED="

call :run_service 1 "S1-Auth (8001)" "services\service-1-auth" 8001 auth_db
if errorlevel 1 set "FAILED=%FAILED% S1"

call :run_service 2 "S2-Users (8002)" "services\service-2-users" 8002 users_db
if errorlevel 1 set "FAILED=%FAILED% S2"

call :run_service 3 "S3-Academic (8003)" "services\service-3-academic" 8003 academic_db
if errorlevel 1 set "FAILED=%FAILED% S3"

call :run_service 4 "S4-Attendance (8004)" "services\service-4-attendance" 8004 attendance_db
if errorlevel 1 set "FAILED=%FAILED% S4"

call :run_service 5 "S5-Notifications (8005)" "services\service-5-notifications" 8005 notifications_db
if errorlevel 1 set "FAILED=%FAILED% S5"

call :run_service 6 "S6-Reports (8006)" "services\service-6-reports" 8006 statistics_db
if errorlevel 1 set "FAILED=%FAILED% S6"

echo.
echo ============================================================
echo  UniTrack - local services
echo ============================================================
echo  S1  Auth           http://127.0.0.1:8001
echo  S2  Users          http://127.0.0.1:8002
echo  S3  Academic       http://127.0.0.1:8003
echo  S4  Attendance     http://127.0.0.1:8004
echo  S5  Notifications  http://127.0.0.1:8005
echo  S6  Reports        http://127.0.0.1:8006
echo ============================================================
if defined FAILED echo  [WARN] Failed to start:%FAILED%
echo  Each service runs in its own Command Prompt window.
echo ============================================================
pause
exit /b 0


:run_service
setlocal EnableExtensions EnableDelayedExpansion
set "SVC_NUM=%~1"
set "SVC_TITLE=%~2"
set "SVC_REL=%~3"
set "SVC_PORT=%~4"
set "SVC_DB=%~5"
set "SVC_DIR=%ROOT%\%SVC_REL%"
set "VENV_PY=%SVC_DIR%\venv\Scripts\python.exe"

if not exist "%SVC_DIR%\manage.py" (
    echo [S%SVC_NUM%] [ERROR] Missing service directory: %SVC_DIR%
    endlocal & exit /b 1
)

if not exist "%VENV_PY%" (
    echo [S%SVC_NUM%] Creating virtual environment...
    %PYTHON_CMD% -m venv "%SVC_DIR%\venv"
    if errorlevel 1 (
        echo [S%SVC_NUM%] [ERROR] Could not create the virtual environment.
        endlocal & exit /b 1
    )

    echo [S%SVC_NUM%] Installing requirements...
    "%VENV_PY%" -m pip install --upgrade pip
    if errorlevel 1 echo [S%SVC_NUM%] [WARN] pip upgrade failed, continuing.

    "%VENV_PY%" -m pip install -r "%SVC_DIR%\requirements.txt"
    if errorlevel 1 (
        echo [S%SVC_NUM%] [ERROR] Requirements installation failed.
        endlocal & exit /b 1
    )
)

set "JWT_SECRET=dev-shared-secret-change-me"
set "RABBITMQ_URL=amqp://unitrack:change-me@127.0.0.1:5672/%%2F"
set "RABBITMQ_ENABLED=False"
set "CONSUL_ENABLED=False"
set "CONSUL_HOST=127.0.0.1"
set "CONSUL_PORT=8500"
set "DEBUG=True"
set "DJANGO_DEBUG=True"
set "ALLOWED_HOSTS=*"
set "DJANGO_ALLOWED_HOSTS=*"

set "DB_HOST=%PG_HOST%"
set "DB_PORT=%PG_PORT%"
set "DB_NAME=%SVC_DB%"
set "DB_USER=%PG_USER%"
set "DB_PASSWORD=%PG_PASSWORD%"
set "USE_SQLITE=False"
set "USE_POSTGRES=True"

if "%PG_RUNNING%"=="1" goto :run_migrate

echo [S%SVC_NUM%] PostgreSQL not available - using SQLite.
set "USE_SQLITE=True"
set "USE_POSTGRES=False"

:run_migrate
pushd "%SVC_DIR%"
echo [S%SVC_NUM%] Running migrations...
"%VENV_PY%" manage.py migrate --noinput
set "MIGRATE_RC=!ERRORLEVEL!"
popd

if "!MIGRATE_RC!"=="0" goto :run_launch

if not "%PG_RUNNING%"=="1" goto :run_migrate_failed

echo [S%SVC_NUM%] [WARN] PostgreSQL migration failed - retrying with SQLite.
set "USE_SQLITE=True"
set "USE_POSTGRES=False"

pushd "%SVC_DIR%"
"%VENV_PY%" manage.py migrate --noinput
set "MIGRATE_RC=!ERRORLEVEL!"
popd

if "!MIGRATE_RC!"=="0" goto :run_launch

:run_migrate_failed
echo [S%SVC_NUM%] [ERROR] Migrations failed. Service not started.
endlocal & exit /b 1

:run_launch
echo [S%SVC_NUM%] Starting %SVC_TITLE%...
start "%SVC_TITLE%" /D "%SVC_DIR%" cmd /k ""%VENV_PY%" manage.py runserver 0.0.0.0:%SVC_PORT%"
endlocal & exit /b 0
