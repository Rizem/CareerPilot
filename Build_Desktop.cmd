@echo off
call "%~dp0Update_Vocanaut.cmd" publish --force
exit /b %errorlevel%
