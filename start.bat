@echo off
set "ROOT=%~dp0"
set "APP=%ROOT%program\bot_app\main.py"
start "" /B pythonw "%APP%"