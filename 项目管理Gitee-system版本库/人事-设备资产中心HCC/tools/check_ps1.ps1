[CmdletBinding()]
param()

$files = @(
    (Join-Path $PSScriptRoot '..\server\deploy\install_agent.ps1'),
    (Join-Path $PSScriptRoot '..\server\deploy\install_admin.ps1'),
    (Join-Path $PSScriptRoot '..\collector\collect_native.ps1'),
    (Join-Path $PSScriptRoot '..\build_release.ps1'),
    (Join-Path $PSScriptRoot '..\start.ps1'),
    (Join-Path $PSScriptRoot '..\stop.ps1')
)

$failed = $false
foreach ($file in $files) {
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile(
        (Resolve-Path -LiteralPath $file),
        [ref]$tokens,
        [ref]$errors
    )
    if ($errors.Count -gt 0) {
        $failed = $true
        Write-Host "$file syntax failed" -ForegroundColor Red
        $errors | ForEach-Object { Write-Host "  $($_.Message)" }
    } else {
        Write-Host "$file syntax OK" -ForegroundColor Green
    }
}
if ($failed) { exit 1 }
