@echo off
set PGPASSWORD=5fgl85NR82ex6dfjhB6sfgh#434hJHGbs
set BACKUP_DIR=C:\Backups

if not exist %BACKUP_DIR% mkdir %BACKUP_DIR%

set DATE=%date:~-4%-%date:~3,2%-%date:~0,2%
set TIME=%time:~0,2%-%time:~3,2%

"C:\Program Files\PostgreSQL\15\bin\pg_dump.exe" -U postgres -d customs_crm -f "%BACKUP_DIR%\customs_crm_%DATE%_%TIME%.sql"

echo Бэкап создан: %BACKUP_DIR%\customs_crm_%DATE%_%TIME%.sql
pause