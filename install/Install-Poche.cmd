<# : -------- batch part: hands this same file to PowerShell --------
@echo off
title Poche - install
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex (${%~f0} | Out-String)"
exit /b
: -------- PowerShell part -------- #>
# Install-Poche.cmd
# Installs Poche into pyRevit from its private GitHub repository, or updates it.
# A small window asks for the read key. The key goes to pyRevit only; it is
# never saved in this file. No admin rights needed.

$Repo = 'https://github.com/shadiaalkhaledi-dot/poche.git'
$Name = 'Poche'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$Paper = [System.Drawing.ColorTranslator]::FromHtml('#F7F6F3')
$Ink   = [System.Drawing.ColorTranslator]::FromHtml('#1B2430')
$Grey  = [System.Drawing.ColorTranslator]::FromHtml('#5D6168')
$Brass = [System.Drawing.ColorTranslator]::FromHtml('#E0960F')

function Say($title, $text, $isError) {
    $icon = if ($isError) { 'Warning' } else { 'Information' }
    [void][System.Windows.Forms.MessageBox]::Show($text, $title, 'OK', $icon)
}

# ---- find pyRevit's command-line tool --------------------------------------
$cli = (Get-Command pyrevit -ErrorAction SilentlyContinue).Source
foreach ($p in @("$env:APPDATA\pyRevit-Master\bin\pyrevit.exe",
                 "$env:ProgramData\pyRevit-Master\bin\pyrevit.exe",
                 "$env:ProgramFiles\pyRevit CLI\pyrevit.exe")) {
    if (-not $cli -and (Test-Path $p)) { $cli = $p }
}
if (-not $cli) {
    Say "Poch$([char]0x00E9)" "pyRevit isn't installed on this computer, so Poch$([char]0x00E9) can't be added.`n`nInstall pyRevit first, then run this again." $true
    exit 1
}

# ---- already installed? then just update -----------------------------------
$installed = (& $cli extensions 2>$null | Out-String) -match "(?im)^\s*$Name\b"
if ($installed) {
    & $cli extensions update $Name | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Say "Poch$([char]0x00E9)" "Poch$([char]0x00E9) is up to date.`n`nIn Revit: pyRevit tab > Reload." $false
    } else {
        Say "Poch$([char]0x00E9)" "Poch$([char]0x00E9) is installed, but the update didn't finish.`nCheck your internet connection and try again." $true
    }
    exit $LASTEXITCODE
}

# ---- the key window ----------------------------------------------------------
$f = New-Object System.Windows.Forms.Form
$f.Text = "Poch$([char]0x00E9)"
$f.ClientSize = New-Object System.Drawing.Size(440, 210)
$f.StartPosition = 'CenterScreen'
$f.FormBorderStyle = 'FixedDialog'
$f.MaximizeBox = $false; $f.MinimizeBox = $false
$f.BackColor = $Paper
$f.Font = New-Object System.Drawing.Font('Segoe UI', 10)

$mark = New-Object System.Windows.Forms.Panel
$mark.Location = New-Object System.Drawing.Point(28, 30); $mark.Size = New-Object System.Drawing.Size(14, 8)
$mark.BackColor = $Brass; $f.Controls.Add($mark)
$mark2 = New-Object System.Windows.Forms.Panel
$mark2.Location = New-Object System.Drawing.Point(50, 30); $mark2.Size = New-Object System.Drawing.Size(14, 8)
$mark2.BackColor = $Brass; $f.Controls.Add($mark2)

$eyebrow = New-Object System.Windows.Forms.Label
$eyebrow.Text = "P O C H $([char]0x00C9)   $([char]0x00B7)   I N S T A L L"
$eyebrow.Location = New-Object System.Drawing.Point(74, 24); $eyebrow.AutoSize = $true
$eyebrow.ForeColor = $Grey; $eyebrow.Font = New-Object System.Drawing.Font('Segoe UI', 9)
$f.Controls.Add($eyebrow)

$head = New-Object System.Windows.Forms.Label
$head.Text = "Paste your Poch$([char]0x00E9) key"
$head.Location = New-Object System.Drawing.Point(26, 52); $head.AutoSize = $true
$head.ForeColor = $Ink; $head.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 15)
$f.Controls.Add($head)

$sub = New-Object System.Windows.Forms.Label
$sub.Text = "You got it from the person who shared Poch$([char]0x00E9) with you."
$sub.Location = New-Object System.Drawing.Point(28, 88); $sub.AutoSize = $true
$sub.ForeColor = $Grey
$f.Controls.Add($sub)

$box = New-Object System.Windows.Forms.TextBox
$box.Location = New-Object System.Drawing.Point(28, 118); $box.Size = New-Object System.Drawing.Size(384, 28)
$box.UseSystemPasswordChar = $true
$box.BorderStyle = 'FixedSingle'
$f.Controls.Add($box)

$ok = New-Object System.Windows.Forms.Button
$ok.Text = 'Install'
$ok.Location = New-Object System.Drawing.Point(312, 160); $ok.Size = New-Object System.Drawing.Size(100, 34)
$ok.FlatStyle = 'Flat'; $ok.FlatAppearance.BorderSize = 0
$ok.BackColor = $Ink; $ok.ForeColor = [System.Drawing.Color]::White
$ok.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 10)
$ok.DialogResult = 'OK'
$f.Controls.Add($ok); $f.AcceptButton = $ok

$cancel = New-Object System.Windows.Forms.Button
$cancel.Text = 'Cancel'
$cancel.Location = New-Object System.Drawing.Point(204, 160); $cancel.Size = New-Object System.Drawing.Size(100, 34)
$cancel.FlatStyle = 'Flat'; $cancel.ForeColor = $Ink; $cancel.BackColor = $Paper
$cancel.DialogResult = 'Cancel'
$f.Controls.Add($cancel); $f.CancelButton = $cancel

$f.Add_Shown({ $box.Focus() })
if ($f.ShowDialog() -ne 'OK') { exit 1 }
$key = $box.Text.Trim()
$f.Dispose()

if (-not $key) { Say "Poch$([char]0x00E9)" 'No key was entered, so nothing was installed.' $true; exit 1 }
if ($key -notmatch '^(github_pat_|ghp_)') {
    Say "Poch$([char]0x00E9)" "That doesn't look like a Poch$([char]0x00E9) key.`nIt should start with github_pat_ . Copy the whole key and try again." $true
    exit 1
}

# ---- install ---------------------------------------------------------------------
& $cli extend ui $Name $Repo "--token=$key" --persist-credentials | Out-Null
$code = $LASTEXITCODE
$key = $null
if ($code -eq 0) {
    Say "Poch$([char]0x00E9)" "Poch$([char]0x00E9) is installed.`n`nIn Revit: pyRevit tab > Reload (or start Revit).`nLater updates: Poch$([char]0x00E9) tab > Help > Update." $false
} else {
    Say "Poch$([char]0x00E9)" "Poch$([char]0x00E9) couldn't be installed.`n`nThe key may be wrong or expired. Ask for a new one and run this again." $true
}
exit $code
