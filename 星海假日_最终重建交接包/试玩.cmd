@echo off
setlocal
rem Starsea Holiday - one-click play launcher.
rem   trial.cmd                  temporary session (discarded when the server stops)
rem   trial.cmd -Slot mysave     named save, resumes from saves\town-mysave.sqlite3
rem   trial.cmd -Port 8123       pick a port
rem   trial.cmd -Rebuild         rebuild the 3D client first
rem Keep this file ASCII only: cmd.exe reads .cmd in the system ANSI codepage,
rem and mojibake in a rem line can break argument forwarding.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\play.ps1" %*
endlocal
