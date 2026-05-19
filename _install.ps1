$ErrorActionPreference='Continue'
Set-Location 'C:\Users\prasadk\Desktop\Code\foundry_mcp_poc'
if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip 2>&1 | Tee-Object _install.log
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt 2>&1 | Tee-Object -Append _install.log
