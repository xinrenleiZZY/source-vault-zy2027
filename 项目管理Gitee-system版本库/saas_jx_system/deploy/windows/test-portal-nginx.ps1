param(
    [string]$NginxRoot = "C:\nginx-1.31.3",
    [string]$Source = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
if (-not $Source) {
    $Source = Join-Path $repoRoot "deploy\nginx\portal.conf"
}
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$targetPath = Join-Path $NginxRoot "conf\portal.conf"
$nginxExe = Join-Path $NginxRoot "nginx.exe"

if (-not (Test-Path -LiteralPath $targetPath)) {
    throw "线上门户配置不存在：$targetPath"
}

$sourceHash = (Get-FileHash -LiteralPath $sourcePath -Algorithm SHA256).Hash
$targetHash = (Get-FileHash -LiteralPath $targetPath -Algorithm SHA256).Hash

Push-Location $NginxRoot
try {
    & $nginxExe -t
    if ($LASTEXITCODE -ne 0) {
        throw "nginx -t 失败"
    }
}
finally {
    Pop-Location
}

[pscustomobject]@{
    Source = $sourcePath
    Target = $targetPath
    SourceSha256 = $sourceHash
    TargetSha256 = $targetHash
    SameContent = $sourceHash -eq $targetHash
} | Format-List
