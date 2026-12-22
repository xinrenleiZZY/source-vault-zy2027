<#
HZX 定时触发任务系统 —— 全机排查脚本

用途：
  在每台 Windows 机器上运行一次，检查是否部署/运行了「HZX 定时任务系统」，
  发现疑似调度器立即 POST 到采集端，结束时再上报完整结果。

用法：
  powershell -ExecutionPolicy Bypass -File .\check-hzx.ps1
  powershell -ExecutionPolicy Bypass -File .\check-hzx.ps1 -Tag "自定义名称"
  powershell -ExecutionPolicy Bypass -File .\check-hzx.ps1 -Deep

不传 -Tag 时，按主网卡 IP 自动命名为「机房A-VM<最后一段>」，
例如 192.168.40.194 -> 机房A-VM194。

只读检查，不修改任务、不停止服务。
#>
param(
    [string]$Collector = 'http://192.168.40.194:6199/collect',
    [string]$Tag = '',
    [string]$NamePrefix = '机房A-VM',
    [switch]$Deep
)

$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'

$script:Result = [ordered]@{
    type         = 'result'
    tag          = $Tag
    hostname     = $env:COMPUTERNAME
    started_at   = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    finished_at  = ''
    duration_sec = 0
    os           = ''
    ips          = @()
    timezone     = ''
    collector    = $Collector
    hit_count    = 0
    collector_sent = $false
    findings     = @()
    checks       = [ordered]@{
        docker      = [ordered]@{ available = $false; containers = @(); compose_projects = @() }
        processes   = @()
        listening   = @()
        http_probes = @()
        scheduled   = @()
        files       = @()
        databases   = @()
    }
}

function Send-Payload {
    param($Payload)
    try {
        $json = $Payload | ConvertTo-Json -Depth 12 -Compress
        Invoke-RestMethod -Method Post -Uri $Collector `
            -ContentType 'application/json; charset=utf-8' `
            -Body ([Text.Encoding]::UTF8.GetBytes($json)) `
            -TimeoutSec 6 | Out-Null
        return $true
    } catch {
        return $false
    }
}

function Add-Finding {
    param(
        [string]$Severity,
        [string]$Kind,
        $Detail
    )
    $script:Result.findings += [ordered]@{
        severity = $Severity
        kind     = $Kind
        detail   = $Detail
        hit_count = $script:Result.hit_count
        time     = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    }
    $script:Result.hit_count = @($script:Result.findings).Count
    Write-Host "[FOUND][$Severity] $Kind" -ForegroundColor Yellow
    Send-Payload ([ordered]@{
        type     = 'hit'
        tag      = $Tag
        hostname = $env:COMPUTERNAME
        ips      = $script:Result.ips
        severity = $Severity
        kind     = $Kind
        detail   = $Detail
        time     = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    }) | Out-Null
}

function Get-RequestsVersion {
    param([string]$Exe)
    if (-not $Exe) { return '' }
    if (-not (Test-Path $Exe)) { return '' }
    try {
        $v = & $Exe -c "import requests;print(requests.__version__)" 2>$null
        if ($v) { return ([string]$v).Trim() }
    } catch { }
    return ''
}

# ==================== 基础信息 ====================
try { $script:Result.os = (Get-CimInstance Win32_OperatingSystem).Caption } catch { }
try {
    $script:Result.ips = @(
        Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        ForEach-Object { $_.IPAddress }
    )
} catch { }
try { $script:Result.timezone = (Get-TimeZone).Id } catch { }

# ==================== 自动命名 ====================
$primaryIp = ''
try {
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
        Sort-Object RouteMetric | Select-Object -First 1
    if ($route) {
        $ipObj = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1
        if ($ipObj) { $primaryIp = $ipObj.IPAddress }
    }
} catch { }
if (-not $primaryIp) {
    $primaryIp = $script:Result.ips |
        Where-Object { $_ -notlike '172.17.*' -and $_ -notlike '172.27.*' } |
        Select-Object -First 1
}
if (-not $Tag -or $Tag.Trim() -eq '') {
    if ($primaryIp) {
        $lastOctet = ($primaryIp -split '\.')[-1]
        $Tag = "$NamePrefix$lastOctet"
    } else {
        $Tag = "$NamePrefix$env:COMPUTERNAME"
    }
}
$script:Result.tag = $Tag
$script:Result['primary_ip'] = $primaryIp

Write-Host "== HZX scan on $env:COMPUTERNAME ==" -ForegroundColor Cyan
Write-Host ("IP: " + ($script:Result.ips -join ', '))
Write-Host ("Name: " + $Tag)
Write-Host ("TZ: " + $script:Result.timezone)

Send-Payload ([ordered]@{
    type     = 'start'
    tag      = $Tag
    hostname = $env:COMPUTERNAME
    primary_ip = $primaryIp
    ips      = $script:Result.ips
    timezone = $script:Result.timezone
    os       = $script:Result.os
    time     = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
}) | Out-Null

# ==================== Docker ====================
$dockerVersion = $null
try { $dockerVersion = (docker version --format '{{.Server.Version}}' 2>$null) } catch { }
if ($dockerVersion) {
    $script:Result.checks.docker.available = $true
    $script:Result.checks.docker['server_version'] = ([string]$dockerVersion).Trim()

    $lines = docker ps -a --format '{{json .}}' 2>$null
    foreach ($line in $lines) {
        if (-not $line) { continue }
        if (-not $line.Trim()) { continue }
        try {
            $c = $line | ConvertFrom-Json
            $script:Result.checks.docker.containers += [ordered]@{
                name   = $c.Names
                image  = $c.Image
                state  = $c.State
                status = $c.Status
                ports  = $c.Ports
            }
        } catch { }
    }

    try {
        $composeRaw = docker compose ls -a --format json 2>$null
        if ($composeRaw) {
            $script:Result.checks.docker.compose_projects = @($composeRaw | ConvertFrom-Json)
        }
    } catch { }

    $candidates = @($script:Result.checks.docker.containers | Where-Object {
        $_.name -ne 'hzx-collector' -and (
            ($_.name -match 'scheduler') -or
            ($_.image -match 'scheduler') -or
            ($_.ports -match '6100|6111')
        )
    })

    foreach ($c in $candidates) {
        $inspect = docker inspect $c.name --format 'created={{.Created}}|started={{.State.StartedAt}}|restart={{.HostConfig.RestartPolicy.Name}}' 2>$null
        $envCmd = "import os;print('APP_NAME='+str(os.environ.get('APP_NAME','')) + '|TIMEZONE='+str(os.environ.get('TIMEZONE','')) + '|FEISHU_APP_ID='+str(os.environ.get('FEISHU_APP_ID','')))"
        $envInfo = docker exec $c.name python -c $envCmd 2>$null
        $reqVer = docker exec $c.name python -c 'import requests;print(requests.__version__)' 2>$null
        $tail = @(docker logs --tail 8 $c.name 2>&1 | ForEach-Object { [string]$_ })

        $detail = [ordered]@{
            name     = $c.name
            image    = $c.image
            state    = $c.state
            status   = $c.status
            ports    = $c.ports
            inspect  = ([string]$inspect).Trim()
            requests = ([string]$reqVer).Trim()
            env      = ([string]$envInfo).Trim()
            log_tail = $tail
        }

        $severity = 'medium'
        if ($c.name -match 'hzx-scheduler' -or $c.image -match 'hzx-scheduler') { $severity = 'high' }
        if (([string]$reqVer).Trim() -eq '2.31.0') { $severity = 'critical' }
        Add-Finding $severity 'docker_container' $detail
    }
}

# ==================== 进程 ====================
$procMatches = @(Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and
    $_.CommandLine -notmatch 'check-hzx\.ps1' -and
    ($_.CommandLine -match '\buvicorn\b|app\.main|app\.scheduler|main:app|scheduler\.py|(?::|--port[=\s]+)6100\b')
})

foreach ($p in $procMatches) {
    $req = ''
    if ($p.Name -match '^python|^py') { $req = Get-RequestsVersion $p.ExecutablePath }
    $created = ''
    if ($p.CreationDate) { $created = ([datetime]$p.CreationDate).ToString('yyyy-MM-dd HH:mm:ss') }
    $detail = [ordered]@{
        pid      = $p.ProcessId
        name     = $p.Name
        path     = $p.ExecutablePath
        command  = $p.CommandLine
        created  = $created
        requests = $req
    }
    $script:Result.checks.processes += $detail
    $severity = 'high'
    if ($req -eq '2.31.0') { $severity = 'critical' }
    Add-Finding $severity 'process' $detail
}

# ==================== 监听端口 ====================
$watchPorts = @(6100, 6111, 6900, 7500, 8001)
try {
    $listeners = @(Get-NetTCPConnection -State Listen | Where-Object { $watchPorts -contains $_.LocalPort })
    $seenPorts = @{}
    foreach ($l in $listeners) {
        if ($seenPorts.ContainsKey([string]$l.LocalPort)) { continue }
        $seenPorts[[string]$l.LocalPort] = $true
        $procName = ''
        $proc = Get-Process -Id $l.OwningProcess -ErrorAction SilentlyContinue
        if ($proc) { $procName = $proc.ProcessName }
        $detail = [ordered]@{
            address = $l.LocalAddress
            port    = $l.LocalPort
            pid     = $l.OwningProcess
            process = $procName
        }
        $script:Result.checks.listening += $detail
        if ($l.LocalPort -eq 6100 -or $l.LocalPort -eq 6111) {
            Add-Finding 'high' 'listening_port' $detail
        }
    }
} catch { }

# ==================== HTTP 指纹 ====================
foreach ($port in @(6100, 6111)) {
    try {
        $app = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/app-info" -TimeoutSec 3
        $detail = [ordered]@{
            port      = $port
            app_name  = $app.app_name
            version   = $app.version
            developer = $app.developer
            timezone  = $app.timezone
            interval  = $app.scheduler_interval_seconds
        }
        $script:Result.checks.http_probes += $detail
        Add-Finding 'critical' 'hzx_app_info' $detail
    } catch {
        $script:Result.checks.http_probes += [ordered]@{ port = $port; error = 'no response' }
    }
}

try {
    $o = Invoke-RestMethod -Uri 'http://127.0.0.1:6900/openapi.json' -TimeoutSec 3
    $script:Result.checks.http_probes += [ordered]@{
        port    = 6900
        title   = $o.info.title
        version = $o.info.version
        paths   = @($o.paths.PSObject.Properties.Name)
    }
} catch { }

# ==================== 计划任务 ====================
try {
    foreach ($t in (Get-ScheduledTask | Where-Object { $_.TaskPath -eq '\' })) {
        $ti = Get-ScheduledTaskInfo -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction SilentlyContinue
        $lastRun = ''
        $lastResult = ''
        if ($ti) {
            if ($ti.LastRunTime) { $lastRun = $ti.LastRunTime.ToString('yyyy-MM-dd HH:mm:ss') }
            $lastResult = $ti.LastTaskResult
        }
        $detail = [ordered]@{
            name        = $t.TaskName
            state       = [string]$t.State
            last_run    = $lastRun
            last_result = $lastResult
            exec        = (($t.Actions | ForEach-Object { $_.Execute }) -join ';')
            args        = (($t.Actions | ForEach-Object { $_.Arguments }) -join ';')
        }
        $script:Result.checks.scheduled += $detail
        if ($t.TaskName -match 'HZX|scheduler|定时|OpenClaw|AutoDownload|预警|预算|新品') {
            Add-Finding 'low' 'scheduled_task' $detail
        }
    }
} catch { }

# ==================== 数据库 ====================
if ($script:Result.checks.docker.available) {
    $dbContainers = @($script:Result.checks.docker.containers | Where-Object {
        ($_.image -match 'postgres') -or ($_.name -match 'scheduler.*db|hzx.*db')
    })
    foreach ($db in $dbContainers) {
        $taskSql = "select name||'|'||enabled||'|'||cron_expr||'|'||coalesce(last_run_time::text,'') from tasks order by name;"
        $tasksOut = docker exec $db.name psql -U hzx -d hzx_scheduler -t -A -c $taskSql 2>$null
        if ($tasksOut) {
            $detail = [ordered]@{
                container = $db.name
                tasks     = @($tasksOut | Where-Object { $_ -and $_.Trim() })
            }
            $script:Result.checks.databases += $detail
            Add-Finding 'critical' 'scheduler_database' $detail
        }
        $logSql = "select t.name||'|'||l.ts::text from task_logs l join tasks t on t.id=l.task_id where l.ts >= now() - interval '2 days' order by l.ts desc limit 30;"
        $logsOut = docker exec $db.name psql -U hzx -d hzx_scheduler -t -A -c $logSql 2>$null
        if ($logsOut) {
            $script:Result.checks.databases += [ordered]@{
                container   = $db.name
                recent_logs = @($logsOut | Where-Object { $_ -and $_.Trim() })
            }
        }
    }
}

# ==================== 文件搜索（可选） ====================
if ($Deep) {
    $roots = @('C:\', 'D:\', 'E:\') | Where-Object { Test-Path $_ }
    foreach ($root in $roots) {
        try {
            $dirs = Get-ChildItem -Path $root -Directory -Recurse -Depth 3 -Filter '*定时触发*' -ErrorAction SilentlyContinue
            foreach ($d in $dirs) {
                $script:Result.checks.files += [ordered]@{ kind = 'project_dir'; path = $d.FullName }
                Add-Finding 'high' 'project_dir' ([ordered]@{ path = $d.FullName })
            }
        } catch { }
        try {
            $wheels = Get-ChildItem -Path $root -Recurse -Depth 4 -Filter 'requests-2.31.0*.whl' -ErrorAction SilentlyContinue
            foreach ($w in $wheels) {
                $script:Result.checks.files += [ordered]@{ kind = 'old_wheel'; path = $w.FullName }
                Add-Finding 'medium' 'old_requests_wheel' ([ordered]@{ path = $w.FullName })
            }
        } catch { }
    }
}

# ==================== 汇总 ====================
$script:Result.finished_at = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
$script:Result.duration_sec = [math]::Round(((Get-Date) - [datetime]$script:Result.started_at).TotalSeconds, 1)
$script:Result.hit_count = @($script:Result.findings).Count

$script:Result.collector_sent = $true
$sent = Send-Payload $script:Result
$script:Result.collector_sent = $sent

$outFile = Join-Path $PSScriptRoot ("hzx-scan-{0}-{1}.json" -f $env:COMPUTERNAME, (Get-Date -Format 'yyyyMMdd-HHmmss'))
try { $script:Result | ConvertTo-Json -Depth 12 | Set-Content -Path $outFile -Encoding UTF8 } catch { }

Write-Host ""
Write-Host "== DONE ==" -ForegroundColor Cyan
Write-Host ("findings: " + $script:Result.hit_count)
if ($sent) {
    Write-Host "collector: ok"
} else {
    Write-Host "collector: FAILED（结果已保存本地）" -ForegroundColor Red
}
Write-Host ("local file: " + $outFile)
