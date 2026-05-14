param([int]$Port = 8765)
$here = $PSScriptRoot
Set-Location $here
Start-Process python -ArgumentList '-m','http.server',"$Port",'--bind','127.0.0.1' -WindowStyle Minimized -WorkingDirectory $here
Start-Sleep -Seconds 1
Start-Process "http://127.0.0.1:$Port/index.html"
