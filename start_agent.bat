@echo off
setlocal
cd /d D:\AI\RemoteControl\backend
if not exist data mkdir data
D:\ProgramData\miniconda3\python.exe agent.py workstation