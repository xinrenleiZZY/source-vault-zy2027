param(
    [string]$Source = (Join-Path $PSScriptRoot "..\_archive\api_raw"),
    [string]$Destination = "\\192.168.40.3\home\yy021-Zenyth-Auto-DB\yy021-api-raw-archive\api_raw"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Source)) {
    Write-Output "No local archive directory: $Source"
    exit 0
}

New-Item -ItemType Directory -Path $Destination -Force | Out-Null

# Move only completed .json/.jsonl files. Temporary .tmp files remain until fully written.
$arguments = @(
    $Source,
    $Destination,
    "/E",
    "/MOV",
    "/IF",
    "*.json",
    "*.jsonl",
    "/R:2",
    "/W:1",
    "/NP",
    "/NFL",
    "/NDL",
    "/NJH",
    "/NJS"
)

& robocopy @arguments
$code = $LASTEXITCODE
if ($code -ge 8) {
    throw "robocopy failed with exit code $code"
}

# Robocopy /MOV may keep an identical source when the destination already exists.
# Remove only source files that have a same-size copy at the NAS destination.
$sourceRoot = (Resolve-Path -LiteralPath $Source).Path.TrimEnd("\")
Get-ChildItem -LiteralPath $Source -Recurse -File |
    Where-Object { $_.Name -like "*.json" -or $_.Name -like "*.jsonl" } |
    ForEach-Object {
        $relative = $_.FullName.Substring($sourceRoot.Length).TrimStart("\")
        $remote = Join-Path $Destination $relative
        if ((Test-Path -LiteralPath $remote) -and
            ((Get-Item -LiteralPath $remote).Length -eq $_.Length)) {
            Remove-Item -LiteralPath $_.FullName -Force
        }
    }

# Remove abandoned temporary files from interrupted archive jobs.
$cutoff = (Get-Date).AddHours(-2)
Get-ChildItem -LiteralPath $Source -Recurse -File |
    Where-Object { $_.Name -like "*.tmp" -and $_.LastWriteTime -lt $cutoff } |
    Remove-Item -Force

exit 0
