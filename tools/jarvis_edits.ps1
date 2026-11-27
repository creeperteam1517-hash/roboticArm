# Shows the code changes Jarvis has suggested. Nothing changes unless you type yes. The arm doesn't move,
# but using or undoing a change restarts Jarvis, which relaxes the servos.
#
#   .\jarvis_edits          look at Jarvis's suggestions
#   .\jarvis_edits -Undo    undo the last change you said yes to

param(
    [switch]$Undo,
    [string]$PiAddress = "",
    [string]$PiUser = "groot_the_builder"
)

. (Join-Path $PSScriptRoot "pi_address.ps1")

$Target = "$PiUser@$PiAddress"
$LocalDir = Join-Path (Split-Path $PSScriptRoot -Parent) "pi"
$Names = @("jarvis.html", "jarvis_chat.py", "jarvis_data.py", "moves.py", "ball.py", "camera.py")

function Get-PiHashes {
    $Found = @{}
    $Lines = ssh -n -o ConnectTimeout=10 $Target "cd ~/roboticArm && sha256sum $($Names -join ' ')"
    if ($LASTEXITCODE -ne 0) { return $null }
    foreach ($Line in $Lines) {
        $Parts = $Line -split '\s+', 2
        $Found[$Parts[1].TrimStart('*')] = $Parts[0]
    }
    return $Found
}

$Before = Get-PiHashes
if ($null -eq $Before) {
    Write-Host "Couldn't read the code on the Pi. Nothing changed. Is the Pi on?" -ForegroundColor Yellow
    exit 1
}
foreach ($Name in $Names) {
    $Local = (Get-FileHash (Join-Path $LocalDir $Name) -Algorithm SHA256).Hash.ToLower()
    if ($Local -ne $Before[$Name]) {
        Write-Host "$Name is different on this PC and the Pi. Nothing changed. Ask Claude to sort it out first." -ForegroundColor Yellow
        exit 1
    }
}

$Option = ""
if ($Undo) { $Option = "--undo" }
ssh -t -o ConnectTimeout=10 $Target "cd ~/roboticArm && python3 review_edits.py $Option"

# Bring approved changes back to this PC, so the next .\deploy doesn't wipe them out.
$After = Get-PiHashes
if ($null -eq $After) {
    Write-Host "Couldn't check the Pi afterwards. Don't run .\deploy yet. Tell Claude." -ForegroundColor Yellow
    exit 1
}
foreach ($Name in $Names) {
    if ($After[$Name] -ne $Before[$Name]) {
        scp -q -o ConnectTimeout=10 "${Target}:roboticArm/$Name" (Join-Path $LocalDir $Name)
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Couldn't copy $Name back to this PC. Don't run .\deploy yet. Tell Claude." -ForegroundColor Yellow
            exit 1
        }
        Write-Host "Saved the new $Name on this PC too." -ForegroundColor Green
    }
}
