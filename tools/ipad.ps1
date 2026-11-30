# Puts Jarvis with hand control on the Pi at a secure address for the iPad: https://<the Pi>:8443
# It runs beside Jarvis, so Jarvis doesn't restart and the arm doesn't go loose. It never moves the arm.
#
#   .\ipad         put it on the Pi and switch it on (also updates it)
#   .\ipad -Off    switch it off

param([switch]$Off, [string]$PiAddress = "", [string]$PiUser = "groot_the_builder")

. (Join-Path $PSScriptRoot "pi_address.ps1")
$Target = "$PiUser@$PiAddress"
$Hand = Join-Path (Split-Path $PSScriptRoot -Parent) "hand"

if ($Off) {
    ssh -n -o BatchMode=yes -o ConnectTimeout=10 $Target "systemctl --user disable --now jarvis-hand"
    if ($LASTEXITCODE -eq 0) { Write-Host "The iPad address is off." -ForegroundColor Green; exit 0 }
    Write-Host "Couldn't reach the Pi, or it was never switched on." -ForegroundColor Yellow
    exit 1
}

Write-Host "Copying hand control to the Pi..."
ssh -n -o BatchMode=yes -o ConnectTimeout=10 $Target "mkdir -p ~/roboticArm/hand ~/.config/systemd/user"
if ($LASTEXITCODE -ne 0) { Write-Host "Couldn't reach the Pi. Nothing was changed." -ForegroundColor Yellow; exit 1 }
$Items = @(Get-ChildItem $Hand -File | Where-Object { $_.Extension -in ".js", ".py", ".html", ".service", ".png" } | ForEach-Object { $_.FullName })
scp -q -o ConnectTimeout=10 $Items "${Target}:roboticArm/hand/"
if ($LASTEXITCODE -ne 0) { Write-Host "The copy didn't finish. It's safe to run this again." -ForegroundColor Yellow; exit 1 }

Write-Host "Switching it on..."
ssh -n $Target "cp ~/roboticArm/hand/jarvis-hand.service ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --quiet jarvis-hand && systemctl --user restart jarvis-hand && sleep 3 && systemctl --user is-active --quiet jarvis-hand"
if ($LASTEXITCODE -ne 0) { Write-Host "It didn't start. The arm didn't move. Share this message with Claude." -ForegroundColor Yellow; exit 1 }
Write-Host "Ready! On the iPad open https://${PiAddress}:8443" -ForegroundColor Green
