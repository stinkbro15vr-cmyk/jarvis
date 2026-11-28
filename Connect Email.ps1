# Connect Email: a small window to connect your email to JARVIS. The app password is checked for real, then saved
# only in JARVIS's .env file on this computer. It is never shown, logged or sent anywhere but your email service.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $env:USERPROFILE '.claude\ember\python\python.exe'
if (-not (Test-Path $python)) { $python = 'python' }
$current = ''
$envFile = Join-Path $root '.env'
if (Test-Path $envFile) { $line = Get-Content $envFile | Where-Object { $_ -match '^\s*EMAIL_ADDRESS\s*=' } | Select-Object -First 1; if ($line) { $current = ($line -split '=', 2)[1].Trim() } }

$cyan = [System.Drawing.Color]::FromArgb(63, 216, 255)
$form = New-Object System.Windows.Forms.Form
$form.Text = 'JARVIS - Connect Email'; $form.Size = New-Object System.Drawing.Size(520, 430); $form.StartPosition = 'CenterScreen'
$form.BackColor = [System.Drawing.Color]::FromArgb(3, 16, 31); $form.ForeColor = [System.Drawing.Color]::FromArgb(223, 247, 255)
$form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false; $form.Font = New-Object System.Drawing.Font('Segoe UI', 10)
function Add-Label($text, $y, $h = 22, $color = $null, $size = 10, $bold = $false) {
  $l = New-Object System.Windows.Forms.Label; $l.Text = $text; $l.Location = New-Object System.Drawing.Point(24, $y); $l.Size = New-Object System.Drawing.Size(460, $h)
  if ($color) { $l.ForeColor = $color }; $l.Font = New-Object System.Drawing.Font('Segoe UI', $size, $(if ($bold) { 'Bold' } else { 'Regular' })); $form.Controls.Add($l); return $l }
Add-Label 'CONNECT EMAIL' 18 28 $cyan 14 $true | Out-Null
Add-Label "1. Turn on 2-Step Verification for your Google account.`n2. Press the button below, name it JARVIS, press Create.`n3. Paste the 16 letters it shows into the box below." 52 66 | Out-Null
$get = New-Object System.Windows.Forms.Button; $get.Text = 'Get an app password'; $get.Location = New-Object System.Drawing.Point(24, 124); $get.Size = New-Object System.Drawing.Size(200, 32)
$get.FlatStyle = 'Flat'; $get.FlatAppearance.BorderColor = $cyan; $get.ForeColor = $cyan
$get.Add_Click({ Start-Process 'https://myaccount.google.com/apppasswords' }); $form.Controls.Add($get)
Add-Label 'Email address' 172 | Out-Null
$address = New-Object System.Windows.Forms.TextBox; $address.Location = New-Object System.Drawing.Point(24, 196); $address.Size = New-Object System.Drawing.Size(456, 26); $address.Text = $current; $form.Controls.Add($address)
Add-Label 'App password (16 letters, not your normal password)' 232 | Out-Null
$secret = New-Object System.Windows.Forms.TextBox; $secret.Location = New-Object System.Drawing.Point(24, 256); $secret.Size = New-Object System.Drawing.Size(456, 26); $secret.UseSystemPasswordChar = $true; $form.Controls.Add($secret)
$status = Add-Label '' 292 44 ([System.Drawing.Color]::FromArgb(110, 155, 178)) 9
$go = New-Object System.Windows.Forms.Button; $go.Text = 'Connect'; $go.Location = New-Object System.Drawing.Point(330, 340); $go.Size = New-Object System.Drawing.Size(150, 36)
$go.FlatStyle = 'Flat'; $go.BackColor = $cyan; $go.ForeColor = [System.Drawing.Color]::FromArgb(1, 18, 29); $go.Font = New-Object System.Drawing.Font('Segoe UI', 10, [System.Drawing.FontStyle]::Bold)
$form.AcceptButton = $go; $form.Controls.Add($go)
$go.Add_Click({
  $status.ForeColor = [System.Drawing.Color]::FromArgb(110, 155, 178); $status.Text = 'Checking with your email service...'; $form.Refresh()
  $info = New-Object System.Diagnostics.ProcessStartInfo; $info.FileName = $python; $info.Arguments = 'setup_email.py --stdin'
  $info.WorkingDirectory = $root; $info.UseShellExecute = $false; $info.RedirectStandardInput = $true; $info.RedirectStandardOutput = $true; $info.CreateNoWindow = $true
  $info.EnvironmentVariables['PYTHONPATH'] = $root
  $run = [System.Diagnostics.Process]::Start($info)
  $run.StandardInput.WriteLine($address.Text.Trim()); $run.StandardInput.WriteLine($secret.Text); $run.StandardInput.Close()
  $answer = $run.StandardOutput.ReadToEnd().Trim(); $run.WaitForExit()
  $line = ($answer -split "`n" | Where-Object { $_ -match '^(OK|NO) ' } | Select-Object -Last 1)
  if ($line -match '^OK ') { $status.ForeColor = [System.Drawing.Color]::FromArgb(77, 255, 176); $status.Text = $line.Substring(3); $secret.Text = ''; $go.Text = 'Done'; $go.Add_Click({ $form.Close() }) }
  elseif ($line) { $status.ForeColor = [System.Drawing.Color]::FromArgb(255, 90, 106); $status.Text = $line.Substring(3) }
  else { $status.ForeColor = [System.Drawing.Color]::FromArgb(255, 90, 106); $status.Text = 'Something went wrong starting the check.' }
})
[void]$form.ShowDialog()
