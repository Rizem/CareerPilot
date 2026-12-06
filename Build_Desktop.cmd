@echo off
call "%~dp0Update_CareerPilot.cmd" publish --force
exit /b %errorlevel%
