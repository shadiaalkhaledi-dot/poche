# Poché for AutoCAD - set up the Claude connector (poche-autocad) on this computer. Optional.
# Run from PowerShell (no admin needed):
#   powershell -ExecutionPolicy Bypass -File "<Poché folder>\cad\connector\install_poche_connector.ps1"
# Safe to run again: each step skips itself if it is already done.

$ErrorActionPreference = 'Stop'
$Conn   = Split-Path -Parent $MyInvocation.MyCommand.Path          # ...\cad\connector
$Cad    = Split-Path -Parent $Conn                                  # ...\cad
$Bundle = Join-Path $Cad 'Poche.bundle'
$Server = Join-Path $Conn 'poche_acad_mcp.py'
function Step($n, $t) { Write-Host ""; Write-Host "[$n] $t" -ForegroundColor Yellow }
function Ok($t)   { Write-Host "    OK  $t" -ForegroundColor Green }
function Bad($t)  { Write-Host "    !!  $t" -ForegroundColor Red }

# 1. Python 3.10+ ---------------------------------------------------------------------------
Step 1 'Python'
function Find-Python {
    $c = @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
           Sort-Object FullName -Descending | Select-Object -ExpandProperty FullName)
    foreach ($p in $c) {
        $v = & $p -c "import sys;print(sys.version_info[0]*100+sys.version_info[1])" 2>$null
        if ($v -and [int]$v -ge 310) { return $p }
    }
    return $null
}
$Py = Find-Python
if (-not $Py) {
    Write-Host '    Not found - installing Python 3.12 for this user (no admin) ...'
    for ($try = 1; $try -le 6 -and -not $Py; $try++) {
        winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements `
            --override '/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1'
        $Py = Find-Python
        if (-not $Py -and $try -lt 6) { Write-Host "    Windows busy (try $try of 6), waiting 2 minutes ..."; Start-Sleep -Seconds 120 }
    }
}
if (-not $Py) { Bad 'Python did not install. Restart the computer and run this again.'; exit 1 }
Ok $Py

# 2. Python packages ----------------------------------------------------------------------------
Step 2 'Python packages'
& $Py -m pip install --upgrade --quiet mcp pywin32
if ($LASTEXITCODE -ne 0) { Bad 'pip failed - copy the red lines above to Claude.'; exit 1 }
& $Py -c "import mcp, win32com.client" 2>$null
if ($LASTEXITCODE -ne 0) { Bad 'Packages installed but do not import - copy the output to Claude.'; exit 1 }
Ok 'mcp, pywin32'

# 3. The add-in itself -----------------------------------------------------------------------------
Step 3 'Poché for AutoCAD add-in'
$Plugins = Join-Path $env:APPDATA 'Autodesk\ApplicationPlugins'
$Dest    = Join-Path $Plugins 'Poche.bundle'
if (Test-Path (Join-Path $Dest 'Contents\Poche.lsp')) { Ok "already installed in $Plugins" }
else {
    if (Get-Process acad -ErrorAction SilentlyContinue) { Bad 'Close AutoCAD first, then run this again.'; exit 1 }
    New-Item -ItemType Directory -Force -Path $Plugins | Out-Null
    Copy-Item $Bundle $Plugins -Recurse
    Ok "copied to $Plugins"
}

# 4. Claude desktop config ----------------------------------------------------------------------------
Step 4 'Claude desktop config (poche-autocad)'
$CfgDir = Join-Path $env:APPDATA 'Claude'
$Cfg    = Join-Path $CfgDir 'claude_desktop_config.json'
New-Item -ItemType Directory -Force -Path $CfgDir | Out-Null
if (Test-Path $Cfg) {
    Copy-Item $Cfg "$Cfg.before-poche.bak" -Force
    $raw = Get-Content $Cfg -Raw
    $j = if ($raw.Trim()) { $raw | ConvertFrom-Json } else { New-Object psobject }
} else { $j = New-Object psobject }
if (-not $j.PSObject.Properties['mcpServers']) { $j | Add-Member -NotePropertyName mcpServers -NotePropertyValue (New-Object psobject) }
$entry = [pscustomobject]@{ command = $Py; args = @($Server) }
if ($j.mcpServers.PSObject.Properties['poche-autocad']) { $j.mcpServers.'poche-autocad' = $entry }
else { $j.mcpServers | Add-Member -NotePropertyName 'poche-autocad' -NotePropertyValue $entry }
[IO.File]::WriteAllText($Cfg, ($j | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
Ok "poche-autocad -> $Server   (old config kept as claude_desktop_config.json.before-poche.bak)"

# 5. Self-test -------------------------------------------------------------------------------------------
Step 5 'Connector self-test'
& $Py -c "import ast,sys;ast.parse(open(sys.argv[1],encoding='utf-8').read())" $Server
if ($LASTEXITCODE -ne 0) { Bad 'poche_acad_mcp.py did not parse.'; exit 1 }
Ok 'connector file reads fine'

Write-Host ""
Write-Host "DONE. Two things left:" -ForegroundColor Cyan
Write-Host "  a. Quit Claude from the system tray (right-click the icon > Quit) and start it again."
Write-Host "  b. Open AutoCAD with a drawing, then ask Claude: Check the poche-autocad status."
