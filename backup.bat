@echo off
set PGPASSWORD=crm_CODE_pass_2026
set BACKUP_DIR=A:\backups
if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"

for /f "tokens=1-3 delims=/ " %%a in ('date /t') do set TODAY=%%c-%%b-%%a

"C:\Program Files\PostgreSQL\15\bin\pg_dump.exe" -U crm_user -h localhost -d customs_crm -F c -b -v -f "%BACKUP_DIR%\customs_crm_%TODAY%.backup"