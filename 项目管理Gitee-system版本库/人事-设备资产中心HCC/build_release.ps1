[CmdletBinding()]
param(
    [switch]$SkipInstall
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Artifacts = Join-Path $Root 'server\artifacts'
$BuildRoot = Join-Path $Root 'build\pyinstaller'
New-Item -ItemType Directory -Path $Artifacts -Force | Out-Null

$ReleaseRoot = Join-Path $Root 'build\release'
Write-Host '===== Building HCC release artifacts =====' -ForegroundColor Cyan
python -c "from PIL import Image, ImageDraw; import os; os.makedirs('assets', exist_ok=True); im=Image.new('RGBA',(256,256),(0,0,0,0)); d=ImageDraw.Draw(im); d.rounded_rectangle((8,8,248,248),radius=62,fill='#122139'); d.rounded_rectangle((45,58,211,178),radius=18,outline='#3ddc97',width=12); d.line((68,133,94,133,111,97,139,163,161,116,190,133),fill='#3ddc97',width=12,joint='curve'); im.save('assets\\hcc.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"

Write-Host '[1/4] Building HostCollector ...' -ForegroundColor Yellow
python -m PyInstaller --noconfirm --clean --workpath $BuildRoot --distpath $ReleaseRoot HostCollector.spec

Write-Host '[2/4] Building HCCAdminTray ...' -ForegroundColor Yellow
python -m PyInstaller --noconfirm --clean --workpath $BuildRoot --distpath $ReleaseRoot HCCAdminTray.spec

Write-Host '[3/4] Packaging agent zip ...' -ForegroundColor Yellow
$AgentZip = Join-Path $Artifacts 'HostCollector.zip'
if (Test-Path -LiteralPath $AgentZip) { Remove-Item -LiteralPath $AgentZip -Force }
Compress-Archive -Path (Join-Path $ReleaseRoot 'HostCollector\*') -DestinationPath $AgentZip -CompressionLevel Optimal

Write-Host '[4/4] Packaging admin zip ...' -ForegroundColor Yellow
$AdminZip = Join-Path $Artifacts 'HCCAdminTray.zip'
if (Test-Path -LiteralPath $AdminZip) { Remove-Item -LiteralPath $AdminZip -Force }
Compress-Archive -Path (Join-Path $ReleaseRoot 'HCCAdminTray\*') -DestinationPath $AdminZip -CompressionLevel Optimal

if (-not $SkipInstall) {
    Write-Host 'Rebuilding Docker service ...' -ForegroundColor Yellow
    docker compose up -d --build
}

Write-Host ''
Write-Host 'Build complete:' -ForegroundColor Green
Get-ChildItem -LiteralPath $Artifacts | Select-Object Name, @{Name='SizeMB';Expression={[math]::Round($_.Length/1MB,2)}} | Format-Table -AutoSize
Write-Host 'Open http://SERVER_IP:7700 and use the Deploy page.' -ForegroundColor Gray
