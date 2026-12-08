<# : -------- batch part: hands this same file to PowerShell --------
@echo off
title Poche - make a key
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex (${%~f0} | Out-String)"
exit /b
: -------- PowerShell part -------- #>
# New-Poche-Key.cmd   (for the owner of the Poche repository only)
# 1. asks who the key is for
# 2. opens GitHub's token page pre-filled (read-only, expiry, name)
# 3. you pick the poche repository, Generate, copy, paste back here
# 4. tests the key, copies a ready-to-send message, logs name/date/last 4 chars
# The full key is never written to disk.

$Owner = 'shadiaalkhaledi-dot'
$RepoName = 'poche'
$CfgDir = Join-Path $env:APPDATA 'Poche'
$CfgFile = Join-Path $CfgDir 'admin.json'
$RegDir = if ($env:OneDriveCommercial) { Join-Path $env:OneDriveCommercial 'Poche-admin' } else { $CfgDir }
if (-not (Test-Path $RegDir)) { New-Item -ItemType Directory -Path $RegDir | Out-Null }
$Register = Join-Path $RegDir 'keys-register.csv'   # backed up by OneDrive, never in GitHub (it holds names)
if (-not (Test-Path $CfgDir)) { New-Item -ItemType Directory -Path $CfgDir | Out-Null }
$cfg = @{ installer_link = '' }
if (Test-Path $CfgFile) { try { $j = Get-Content $CfgFile -Raw | ConvertFrom-Json; $cfg.installer_link = $j.installer_link } catch {} }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Web
[System.Windows.Forms.Application]::EnableVisualStyles()
$Paper = [System.Drawing.ColorTranslator]::FromHtml('#F7F6F3')
$Ink   = [System.Drawing.ColorTranslator]::FromHtml('#1B2430')
$Grey  = [System.Drawing.ColorTranslator]::FromHtml('#5D6168')
$Brass = [System.Drawing.ColorTranslator]::FromHtml('#E0960F')

function New-PocheForm($heading, $subtext, $height) {
    $f = New-Object System.Windows.Forms.Form
    $f.Text = "Poch$([char]0x00E9) $([char]0x00B7) key maker"
    $f.ClientSize = New-Object System.Drawing.Size(480, $height)
    $f.StartPosition = 'CenterScreen'; $f.FormBorderStyle = 'FixedDialog'
    $f.MaximizeBox = $false; $f.MinimizeBox = $false
    $f.BackColor = $Paper; $f.Font = New-Object System.Drawing.Font('Segoe UI', 10)
    foreach ($x in 28, 50) {
        $m = New-Object System.Windows.Forms.Panel
        $m.Location = New-Object System.Drawing.Point($x, 30); $m.Size = New-Object System.Drawing.Size(14, 8)
        $m.BackColor = $Brass; $f.Controls.Add($m)
    }
    $e = New-Object System.Windows.Forms.Label
    $e.Text = "P O C H $([char]0x00C9)   $([char]0x00B7)   K E Y S"; $e.Location = New-Object System.Drawing.Point(74, 24)
    $e.AutoSize = $true; $e.ForeColor = $Grey; $e.Font = New-Object System.Drawing.Font('Segoe UI', 9)
    $f.Controls.Add($e)
    $h = New-Object System.Windows.Forms.Label
    $h.Text = $heading; $h.Location = New-Object System.Drawing.Point(26, 52); $h.AutoSize = $true
    $h.ForeColor = $Ink; $h.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 15)
    $f.Controls.Add($h)
    $s = New-Object System.Windows.Forms.Label
    $s.Text = $subtext; $s.Location = New-Object System.Drawing.Point(28, 88)
    $s.Size = New-Object System.Drawing.Size(424, 60); $s.ForeColor = $Grey
    $f.Controls.Add($s)
    return $f
}
function Add-Box($f, $y, $label, $value, $masked) {
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $label; $l.Location = New-Object System.Drawing.Point(28, $y); $l.AutoSize = $true; $l.ForeColor = $Ink
    $f.Controls.Add($l)
    $b = New-Object System.Windows.Forms.TextBox
    $b.Location = New-Object System.Drawing.Point(28, ($y + 22)); $b.Size = New-Object System.Drawing.Size(424, 28)
    $b.BorderStyle = 'FixedSingle'; $b.Text = $value; $b.UseSystemPasswordChar = [bool]$masked
    $f.Controls.Add($b); return $b
}
function Add-Buttons($f, $y, $okText) {
    $ok = New-Object System.Windows.Forms.Button
    $ok.Text = $okText; $ok.Location = New-Object System.Drawing.Point(332, $y); $ok.Size = New-Object System.Drawing.Size(120, 34)
    $ok.FlatStyle = 'Flat'; $ok.FlatAppearance.BorderSize = 0; $ok.BackColor = $Ink
    $ok.ForeColor = [System.Drawing.Color]::White; $ok.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 10)
    $ok.DialogResult = 'OK'; $f.Controls.Add($ok); $f.AcceptButton = $ok
    $c = New-Object System.Windows.Forms.Button
    $c.Text = 'Cancel'; $c.Location = New-Object System.Drawing.Point(224, $y); $c.Size = New-Object System.Drawing.Size(100, 34)
    $c.FlatStyle = 'Flat'; $c.ForeColor = $Ink; $c.BackColor = $Paper
    $c.DialogResult = 'Cancel'; $f.Controls.Add($c); $f.CancelButton = $c
}
function Say($text, $isError) {
    $icon = if ($isError) { 'Warning' } else { 'Information' }
    [void][System.Windows.Forms.MessageBox]::Show($text, "Poch$([char]0x00E9) $([char]0x00B7) key maker", 'OK', $icon)
}

# ---- step 1: who, how long, installer link -------------------------------------
$f = New-PocheForm 'Make a key' "Who is this key for? It gives read-only access to Poch$([char]0x00E9), nothing else." 330
$nameBox = Add-Box $f 140 'Person''s name' '' $false
$l = New-Object System.Windows.Forms.Label
$l.Text = 'Key lasts'; $l.Location = New-Object System.Drawing.Point(28, 196); $l.AutoSize = $true; $l.ForeColor = $Ink
$f.Controls.Add($l)
$days = New-Object System.Windows.Forms.ComboBox
$days.DropDownStyle = 'DropDownList'; [void]$days.Items.AddRange(@('90 days', '180 days', '1 year'))
$days.SelectedIndex = 2; $days.Location = New-Object System.Drawing.Point(28, 218); $days.Size = New-Object System.Drawing.Size(140, 28)
$f.Controls.Add($days)
$linkBox = New-Object System.Windows.Forms.TextBox
$linkBox.Location = New-Object System.Drawing.Point(188, 218); $linkBox.Size = New-Object System.Drawing.Size(264, 28)
$linkBox.BorderStyle = 'FixedSingle'; $f.Controls.Add($linkBox)
$ll = New-Object System.Windows.Forms.Label
$ll.Text = 'Installer link (OneDrive / Teams)'; $ll.Location = New-Object System.Drawing.Point(188, 196); $ll.AutoSize = $true; $ll.ForeColor = $Ink
$f.Controls.Add($ll)
$linkBox.Text = $cfg.installer_link
Add-Buttons $f 276 'Next'
if ($f.ShowDialog() -ne 'OK') { exit 1 }
$person = $nameBox.Text.Trim(); $link = $linkBox.Text.Trim()
$expDays = @(90, 180, 366)[$days.SelectedIndex]
if (-not $person) { Say 'Enter the person''s name.' $true; exit 1 }
if ($link) { @{ installer_link = $link } | ConvertTo-Json | Set-Content $CfgFile -Encoding UTF8 }

# ---- step 2: open the pre-filled GitHub page ---------------------------------------
$tokenName = ("Poch$([char]0x00E9) - " + $person); if ($tokenName.Length -gt 40) { $tokenName = $tokenName.Substring(0, 40) }
$q = 'name=' + [System.Web.HttpUtility]::UrlEncode($tokenName) +
     '&description=' + [System.Web.HttpUtility]::UrlEncode("Read-only key for Poch$([char]0x00E9) ($person). Made $(Get-Date -Format yyyy-MM-dd).") +
     "&expires_in=$expDays&contents=read"
Start-Process ("https://github.com/settings/personal-access-tokens/new?" + $q)

# ---- step 3: paste the key back, test it ----------------------------------------------
$f = New-PocheForm 'Paste the new key' ("GitHub's page is open, already filled in. Under Repository access choose 'Only select repositories' > $RepoName. Then Generate token, copy it, and paste it here.") 270
$keyBox = Add-Box $f 150 'Key' '' $true
Add-Buttons $f 214 'Test and finish'
$f.Add_Shown({ $keyBox.Focus() })
if ($f.ShowDialog() -ne 'OK') { exit 1 }
$key = $keyBox.Text.Trim()
if ($key -notmatch '^github_pat_') { Say 'That isn''t a fine-grained key (it should start with github_pat_).' $true; exit 1 }

try {
    $null = Invoke-RestMethod -Uri "https://api.github.com/repos/$Owner/$RepoName" -Headers @{ Authorization = "Bearer $key"; 'User-Agent' = 'poche-key-maker' }
} catch {
    Say "The key doesn't open the $RepoName repository.`n`nOn GitHub, check Repository access includes '$RepoName', then run this again." $true
    exit 1
}

# ---- step 4: message, register ------------------------------------------------------------
$expires = (Get-Date).AddDays($expDays).ToString('yyyy-MM-dd')
$linkLine = if ($link) { $link } else { '[INSTALLER LINK]' }
$msg = @"
Hi $person, here's Poch$([char]0x00E9), my small Revit toolbar.

1. Download and run the installer: $linkLine
2. When it asks for a key, paste this:
   $key
3. In Revit: pyRevit tab > Reload. The Poch$([char]0x00E9) tab appears.

The key is just for you and expires on $expires. Updates: Poch$([char]0x00E9) tab > Help > Update.
"@
Set-Clipboard -Value $msg
$last4 = $key.Substring($key.Length - 4)
if (-not (Test-Path $Register)) { 'date,person,expires,key_ends_with' | Set-Content $Register -Encoding UTF8 }
"$(Get-Date -Format yyyy-MM-dd),""$person"",$expires,$last4" | Add-Content $Register -Encoding UTF8
$key = $null

Say ("Key works. The message for $person is on your clipboard: paste it into Teams or email.`n`nLogged in $Register (name, date, last 4 characters only).") $false
