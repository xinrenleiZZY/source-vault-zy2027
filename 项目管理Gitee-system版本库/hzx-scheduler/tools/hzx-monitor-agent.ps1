#requires -Version 5.1
<#
SYNOPSIS
  HZX 定时唤醒机器人实时监控代理。

DESCRIPTION
  在需要监控的 Windows 机器上持续运行本脚本。代理会检查 Docker、进程、
  本机端口和 /api/app-info 指纹，并将结果发送到采集端。

  上报内容包括：机器名/别名、IP、机器人名称、App ID、Open ID、运行实例、
  容器或进程启动时间。不会读取或上报 App Secret、数据库密码、Webhook 密钥。

EXAMPLES
  # 持续监控，默认每 10 秒上报一次
  powershell -ExecutionPolicy Bypass -File .\hzx-monitor-agent.ps1 `
    -Collector http://192.168.40.194:6199/collect

  # 只采集并打印 JSON，不发送
  powershell -ExecutionPolicy Bypass -File .\hzx-monitor-agent.ps1 -Once -NoSend

  # 采集端启用 COLLECTOR_TOKEN 时
  powershell -ExecutionPolicy Bypass -File .\hzx-monitor-agent.ps1 `
    -Collector http://192.168.40.194:6199/collect -Token "你的令牌"
#>
[CmdletBinding()]
param(
    [string]$Collector = 'http://192.168.40.194:6199/collect',
    [ValidateRange(3, 3600)]
    [int]$IntervalSeconds = 10,
    [string]$Tag = '',
    [string]$NamePrefix = '机房A-VM',
    [string]$Token = '',
    [int[]]$WatchPorts = @(6100, 6111, 6900),
    [switch]$Once,
    [switch]$NoSend,
    [string]$LogFile = '',
    [string]$AuditFile = '',
    [string]$ConfigFile = '',
    [string]$StatusFile = '',
    [switch]$Tray
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$script:AgentVersion = '1.2.0'
$script:StartedAt = (Get-Date).ToUniversalTime().ToString('o')
$script:AgentId = ''
$script:ConfigData = @{}
$script:MonitorUrl = 'http://192.168.40.194:6199/monitor'
$script:MonitoringEnabled = $true

if (-not $ConfigFile -and $Tray) {
    $ConfigFile = Join-Path $PSScriptRoot 'config.json'
}
if ($ConfigFile -and (Test-Path -LiteralPath $ConfigFile -PathType Leaf)) {
    try {
        $rawConfig = (Get-Content -Raw -LiteralPath $ConfigFile -Encoding UTF8).TrimStart([char]0xFEFF)
        $savedConfig = $rawConfig | ConvertFrom-Json
        $script:ConfigData = @{}
        foreach ($property in $savedConfig.PSObject.Properties) {
            $script:ConfigData[$property.Name] = $property.Value
        }
        if ($savedConfig.collector) { $Collector = [string]$savedConfig.collector }
        if ($savedConfig.interval_seconds) {
            $IntervalSeconds = [Math]::Max(3, [Math]::Min(3600, [int]$savedConfig.interval_seconds))
        }
        if ($null -ne $savedConfig.tag) { $Tag = [string]$savedConfig.tag }
        if ($savedConfig.name_prefix) { $NamePrefix = [string]$savedConfig.name_prefix }
        if ($savedConfig.token) { $Token = [string]$savedConfig.token }
        if ($null -ne $savedConfig.watch_ports) {
            $WatchPorts = @($savedConfig.watch_ports | ForEach-Object { [int]$_ })
        }
        if ($savedConfig.audit_file) { $AuditFile = [string]$savedConfig.audit_file }
        if (-not $LogFile -and $savedConfig.log_file) { $LogFile = [string]$savedConfig.log_file }
        if (-not $StatusFile -and $savedConfig.status_file) { $StatusFile = [string]$savedConfig.status_file }
        if ($savedConfig.monitor_url) { $script:MonitorUrl = [string]$savedConfig.monitor_url }
        if ($null -ne $savedConfig.enabled) { $script:MonitoringEnabled = [bool]$savedConfig.enabled }
    } catch {
        Write-Warning "读取托盘配置失败: $($_.Exception.Message)"
    }
}
if ($Tray -and -not $LogFile) {
    $LogFile = Join-Path (Join-Path $PSScriptRoot 'logs') 'agent.log'
}
if ($Tray -and -not $StatusFile) {
    $StatusFile = Join-Path (Join-Path $PSScriptRoot 'logs') 'status.json'
}
if (-not $script:MonitorUrl -or $script:MonitorUrl -eq 'http://192.168.40.194:6199/monitor') {
    try {
        $collectorUri = [uri]$Collector
        $script:MonitorUrl = '{0}://{1}:{2}/monitor' -f $collectorUri.Scheme, $collectorUri.Host, $collectorUri.Port
    } catch {
    }
}

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch {
}

function Write-AgentLog {
    param(
        [string]$Message,
        [ValidateSet('INFO', 'WARN', 'ERROR')]
        [string]$Level = 'INFO'
    )
    $line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    Write-Host $line
    if ($LogFile) {
        try {
            Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 -ErrorAction Stop
        } catch {
        }
    }
}

function Write-MonitorStatus {
    param(
        [bool]$Success,
        $Payload,
        [string]$ErrorMessage = ''
    )
    if (-not $StatusFile) {
        return
    }
    try {
        $statusDir = Split-Path -Parent $StatusFile
        if ($statusDir) {
            New-Item -ItemType Directory -Path $statusDir -Force | Out-Null
        }
        $requests = @()
        $latestRequest = $null
        if ($null -ne $Payload) {
            $requests = @($Payload.feishu_requests)
            if ($requests.Count -gt 0) {
                $latestRequest = @($requests | Sort-Object -Property called_at | Select-Object -Last 1)[0]
            }
        }
        $instances = @()
        $bots = @()
        if ($null -ne $Payload) {
            foreach ($instance in @($Payload.instances)) {
                $instances += [ordered]@{
                    kind = [string]$instance.kind
                    name = [string]$instance.name
                    running = [bool]$instance.running
                    status = [string]$instance.status
                }
            }
            foreach ($bot in @($Payload.bot_accounts)) {
                $bots += [ordered]@{
                    name = [string]$bot.name
                    app_id = [string]$bot.app_id
                }
            }
        }
        $status = [ordered]@{
            ok = $Success
            checked_at = (Get-Date).ToUniversalTime().ToString('o')
            agent_version = $script:AgentVersion
            agent_id = $script:AgentId
            tag = if ($Payload) { [string]$Payload.tag } else { $Tag }
            hostname = [string]$env:COMPUTERNAME
            primary_ip = if ($Payload) { [string]$Payload.primary_ip } else { '' }
            running = if ($Payload) { [bool]$Payload.running } else { $false }
            collector = $Collector
            instance_count = @($instances | Where-Object { $_.running }).Count
            instances = $instances
            bots = $bots
            request_count = $requests.Count
            message_chat_count = @($requests | Where-Object {
                $_.endpoint -like '/open-apis/im/v1/messages?receive_id_type=chat_id*'
            }).Count
            token_request_count = @($requests | Where-Object {
                $_.endpoint -eq '/open-apis/auth/v3/tenant_access_token/internal'
            }).Count
            latest_request = $latestRequest
            error = $ErrorMessage
        }
        $json = $status | ConvertTo-Json -Depth 10
        $tempFile = $StatusFile + '.tmp'
        [IO.File]::WriteAllText($tempFile, $json, [Text.UTF8Encoding]::new($false))
        Move-Item -LiteralPath $tempFile -Destination $StatusFile -Force
    } catch {
        Write-AgentLog ('write status failed: {0}' -f $_.Exception.Message) 'WARN'
    }
}

function Get-PrimaryIp {
    param([string[]]$Ips)
    try {
        $routes = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop |
            Sort-Object @{ Expression = 'InterfaceMetric'; Ascending = $true },
                        @{ Expression = 'RouteMetric'; Ascending = $true })
        foreach ($route in $routes) {
            $address = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue |
                Where-Object {
                    $_.IPAddress -notlike '127.*' -and
                    $_.IPAddress -notlike '169.254.*'
                } |
                Select-Object -First 1
            if ($address) {
                return [string]$address.IPAddress
            }
        }
    } catch {
    }

    $fallback = @($Ips | Where-Object {
        $_ -notlike '127.*' -and
        $_ -notlike '169.254.*' -and
        $_ -notlike '172.17.*' -and
        $_ -notlike '172.18.*' -and
        $_ -notlike '172.19.*'
    } | Select-Object -First 1)
    if ($fallback.Count -gt 0) {
        return [string]$fallback[0]
    }
    return ''
}

function Get-MachineAgentId {
    param([string]$PrimaryIp)
    $machineGuid = ''
    try {
        $machineGuid = [string](Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Cryptography' -Name MachineGuid -ErrorAction Stop).MachineGuid
    } catch {
    }
    $seed = $machineGuid
    if (-not $seed) {
        $seed = '{0}|{1}' -f $env:COMPUTERNAME, $PrimaryIp
    }
    try {
        $sha = [Security.Cryptography.SHA256]::Create()
        $bytes = [Text.Encoding]::UTF8.GetBytes($seed)
        $hash = ([BitConverter]::ToString($sha.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant()
        return '{0}-{1}' -f $env:COMPUTERNAME, $hash.Substring(0, 12)
    } catch {
        return '{0}-{1}' -f $env:COMPUTERNAME, $PrimaryIp
    }
}

function Get-ListenerSnapshot {
    try {
        return @(Get-NetTCPConnection -State Listen -ErrorAction Stop | ForEach-Object {
            [pscustomobject]@{
                Address = [string]$_.LocalAddress
                Port = [int]$_.LocalPort
                Pid = [int]$_.OwningProcess
            }
        })
    } catch {
        return @()
    }
}

function Test-HzxAppInfo {
    param($Info)
    if (-not $Info) {
        return $false
    }
    $appName = [string]$Info.app_name
    $developer = [string]$Info.developer
    $phone = [string]$Info.phone
    if ($appName -match 'HZX|定时唤醒|定时触发') {
        return $true
    }
    if ($phone -eq '18072740843') {
        return $true
    }
    if ($developer -match '钟' -and $Info.timezone -and $Info.scheduler_interval_seconds) {
        return $true
    }
    return $false
}

function Get-AppInfo {
    param(
        [int]$Port,
        [hashtable]$Cache
    )
    $key = [string]$Port
    if ($Cache.ContainsKey($key)) {
        return $Cache[$key]
    }
    $result = $null
    if ($Port -gt 0) {
        $response = $null
        $reader = $null
        try {
            $request = [Net.WebRequest]::Create(('http://127.0.0.1:{0}/api/app-info' -f $Port))
            $request.Timeout = 2000
            $request.ReadWriteTimeout = 2000
            $request.Proxy = $null
            $response = $request.GetResponse()
            $reader = New-Object IO.StreamReader($response.GetResponseStream(), [Text.Encoding]::UTF8)
            $json = $reader.ReadToEnd()
            $info = $json | ConvertFrom-Json
            if (Test-HzxAppInfo $info) {
                $result = [ordered]@{
                    reachable = $true
                    is_hzx = $true
                    port = $Port
                    app_name = [string]$info.app_name
                    version = [string]$info.version
                    developer = [string]$info.developer
                    timezone = [string]$info.timezone
                    scheduler_interval_seconds = $info.scheduler_interval_seconds
                }
            }
        } catch {
        } finally {
            if ($reader) {
                $reader.Dispose()
            }
            if ($response) {
                $response.Dispose()
            }
        }
    }
    $Cache[$key] = $result
    return $result
}

function Get-PublishedPorts {
    param($Inspect)
    $ports = @()
    try {
        foreach ($entry in $Inspect.NetworkSettings.Ports.PSObject.Properties) {
            foreach ($binding in @($entry.Value)) {
                if ($binding -and $binding.HostPort) {
                    $ports += [int]$binding.HostPort
                }
            }
        }
    } catch {
    }
    return @($ports | Sort-Object -Unique)
}

function Get-ContainerLabels {
    param($Container)
    $labels = @{}
    try {
        # Docker 29 的 {{json .}} 中 Labels 仍是逗号分隔的 key=value 文本，
        # 不能直接交给 ConvertFrom-Json。
        foreach ($segment in (([string]$Container.Labels) -split ',')) {
            $index = $segment.IndexOf('=')
            if ($index -gt 0) {
                $labels[$segment.Substring(0, $index)] = $segment.Substring($index + 1)
            }
        }
    } catch {
    }
    return $labels
}

function Get-PortProxySnapshot {
    $rules = @{}
    try {
        $lines = @(& netsh interface portproxy show v4tov4 2>$null)
        foreach ($line in $lines) {
            $match = [regex]::Match(
                ([string]$line),
                '^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+(\d+)\s+(\d{1,3}(?:\.\d{1,3}){3})\s+(\d+)\s*$'
            )
            if (-not $match.Success) {
                continue
            }
            $rule = [ordered]@{
                listen_address = $match.Groups[1].Value
                listen_port = [int]$match.Groups[2].Value
                connect_address = $match.Groups[3].Value
                connect_port = [int]$match.Groups[4].Value
            }
            $rules[[string]$rule.listen_port] = $rule
        }
    } catch {
    }
    return $rules
}

function Read-DockerBotAccounts {
    param(
        [string]$DbContainer,
        [string]$ComposeProject
    )
    $result = [ordered]@{
        accounts = @()
        task_total = 0
        task_enabled = 0
    }
    if (-not $DbContainer) {
        return $result
    }

    $botSql = "select coalesce(name,'')||'|'||coalesce(app_id,'')||'|'||coalesce(open_id,'') from bot_accounts order by name;"
    try {
        $botOutput = (& docker exec $DbContainer psql -U hzx -d hzx_scheduler -t -A -c $botSql 2>$null | Out-String)
        if ($LASTEXITCODE -eq 0) {
            foreach ($row in ($botOutput -split '\r?\n')) {
                $text = ([string]$row).Trim()
                if (-not $text) {
                    continue
                }
                $parts = $text -split '\|', 3
                if ($parts.Count -lt 2) {
                    continue
                }
                $result.accounts += [ordered]@{
                    name = [string]$parts[0]
                    app_id = [string]$parts[1]
                    open_id = if ($parts.Count -ge 3) { [string]$parts[2] } else { '' }
                    source = $ComposeProject
                    database_container = $DbContainer
                }
            }
        }
    } catch {
    }

    $taskSql = 'select count(*)||''|''||count(*) filter (where enabled) from tasks;'
    try {
        $summaryOutput = (& docker exec $DbContainer psql -U hzx -d hzx_scheduler -t -A -c $taskSql 2>$null | Out-String)
        foreach ($row in ($summaryOutput -split '\r?\n')) {
            $parts = (([string]$row).Trim()) -split '\|', 2
            if ($parts.Count -eq 2) {
                $result.task_total = [int]$parts[0]
                $result.task_enabled = [int]$parts[1]
                break
            }
        }
    } catch {
    }
    return $result
}

function Get-DockerSnapshot {
    param([hashtable]$AppInfoCache)
    $snapshot = [ordered]@{
        available = $false
        version = ''
        apps = @()
        bots = @()
        task_summary = @()
        ports = @()
    }
    $dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
    if (-not $dockerCommand) {
        return $snapshot
    }

    try {
        $version = & docker version --format '{{.Server.Version}}' 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $version) {
            return $snapshot
        }
        $snapshot.available = $true
        $snapshot.version = ([string]$version).Trim()
    } catch {
        return $snapshot
    }

    $containers = @()
    try {
        foreach ($line in @(& docker ps -a --format '{{json .}}' 2>$null)) {
            $text = ([string]$line).Trim()
            if (-not $text) {
                continue
            }
            try {
                $container = $text | ConvertFrom-Json
                $labels = Get-ContainerLabels $container
                $containers += [pscustomobject]@{
                    Raw = $container
                    Name = ([string]$container.Names).Trim()
                    Image = ([string]$container.Image).Trim()
                    Command = ([string]$container.Command).Trim()
                    Status = ([string]$container.Status).Trim()
                    State = ([string]$container.State).Trim()
                    Ports = ([string]$container.Ports).Trim()
                    ComposeProject = [string]$labels['com.docker.compose.project']
                    ComposeService = [string]$labels['com.docker.compose.service']
                    WorkingDir = [string]$labels['com.docker.compose.project.working_dir']
                    ConfigFile = [string]$labels['com.docker.compose.project.config_files']
                }
            } catch {
            }
        }
    } catch {
    }

    $appContainers = @($containers | Where-Object {
        $isCollector = $_.Name -match 'hzx-collector' -or $_.Command -match 'collector\.py'
        $isDatabase = (
            $_.ComposeService -eq 'db' -or
            $_.Name -match '(^|[-_])db($|[-_])' -or
            $_.Image -match '^postgres'
        )
        if ($isCollector -or $isDatabase) {
            return $false
        }
        $haystack = '{0} {1} {2} {3} {4}' -f $_.Name, $_.Image, $_.WorkingDir, $_.ConfigFile, $_.Command
        return (
            $_.Name -match '^hzx-scheduler-app$' -or
            $_.Image -match 'hzx[-_]scheduler' -or
            ($_.ComposeProject -eq 'hzx-scheduler' -and $_.ComposeService -eq 'app') -or
            $haystack -match '定时触发任务系统' -or
            ($_.Command -match 'uvicorn\s+app\.main:app' -and $_.Ports -match '(^|[^0-9])6100([^0-9]|$)')
        )
    })

    $allBots = @()
    $allTaskSummary = @()
    foreach ($container in $appContainers) {
        $inspect = $null
        try {
            $rawInspect = @(& docker inspect --type container $container.Name 2>$null)
            if ($LASTEXITCODE -eq 0 -and $rawInspect.Count -gt 0) {
                $inspect = @(($rawInspect -join "`n") | ConvertFrom-Json)[0]
            }
        } catch {
        }

        $hostPorts = @()
        $startedAt = ''
        $createdAt = ''
        $running = ($container.State -eq 'running')
        if ($inspect) {
            $hostPorts = Get-PublishedPorts $inspect
            $running = [bool]$inspect.State.Running
            $startedAt = [string]$inspect.State.StartedAt
            $createdAt = [string]$inspect.Created
        } else {
            $snapshot.ports += @($container.Ports -split '[^0-9]+' | Where-Object { $_ })
        }

        $snapshot.ports += $hostPorts
        $appInfo = $null
        foreach ($port in @($hostPorts | Sort-Object)) {
            $appInfo = Get-AppInfo -Port ([int]$port) -Cache $AppInfoCache
            if ($appInfo) {
                break
            }
        }

        $containerId = if ($inspect -and $inspect.Id) { ([string]$inspect.Id).Substring(0, [Math]::Min(12, ([string]$inspect.Id).Length)) } else { $container.Name }
        $snapshot.apps += [ordered]@{
            key = 'docker:{0}' -f $containerId
            kind = 'docker'
            id = $containerId
            name = $container.Name
            image = $container.Image
            running = $running
            state = $container.State
            status = $container.Status
            compose_project = $container.ComposeProject
            compose_service = $container.ComposeService
            working_dir = $container.WorkingDir
            config_file = $container.ConfigFile
            host_ports = @($hostPorts | Sort-Object -Unique)
            created_at = $createdAt
            started_at = $startedAt
            app_info = $appInfo
        }

        if ($container.ComposeProject -and $running) {
            $dbContainer = @($containers | Where-Object {
                $_.ComposeProject -eq $container.ComposeProject -and
                $_.ComposeService -eq 'db' -and
                $_.State -eq 'running'
            } | Select-Object -First 1)
            if ($dbContainer.Count -gt 0) {
                $dbData = Read-DockerBotAccounts -DbContainer $dbContainer[0].Name -ComposeProject $container.ComposeProject
                $allBots += @($dbData.accounts)
                $allTaskSummary += [ordered]@{
                    compose_project = $container.ComposeProject
                    database_container = $dbContainer[0].Name
                    total = $dbData.task_total
                    enabled = $dbData.task_enabled
                }
            }
        }
    }

    $uniqueBots = @{}
    $botList = @()
    foreach ($bot in $allBots) {
        $botKey = [string]$bot.app_id
        if ($botKey -and -not $uniqueBots.ContainsKey($botKey)) {
            $uniqueBots[$botKey] = $true
            $botList += $bot
        }
    }
    $snapshot.bots = @($botList)

    $uniqueTasks = @{}
    $taskList = @()
    foreach ($taskItem in $allTaskSummary) {
        $taskKey = '{0}|{1}' -f $taskItem.compose_project, $taskItem.database_container
        if (-not $uniqueTasks.ContainsKey($taskKey)) {
            $uniqueTasks[$taskKey] = $true
            $taskList += $taskItem
        }
    }
    $snapshot.task_summary = @($taskList)
    $snapshot.ports = @($snapshot.ports | Where-Object { $_ -gt 0 } | Sort-Object -Unique)
    return $snapshot
}

function Get-ProcessSnapshot {
    param(
        [object[]]$Listeners,
        [hashtable]$AppInfoCache
    )
    $portsByPid = @{}
    foreach ($listener in @($Listeners)) {
        $pidKey = [string]$listener.Pid
        if (-not $portsByPid.ContainsKey($pidKey)) {
            $portsByPid[$pidKey] = @()
        }
        $portsByPid[$pidKey] += [int]$listener.Port
    }

    $instances = @()
    $candidates = @()
    try {
        $candidates = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
            $_.ProcessId -ne $PID -and
            $_.Name -match '^(python|pythonw|py)(\.exe)?$' -and
            $_.CommandLine -match '(?i)(uvicorn|app\.main:app|app\.scheduler|scheduler\.py|定时触发任务系统|hzx-scheduler)'
        })
    } catch {
    }

    foreach ($process in $candidates) {
        $procPorts = @()
        $pidKey = [string]$process.ProcessId
        if ($portsByPid.ContainsKey($pidKey)) {
            $procPorts = @($portsByPid[$pidKey] | Sort-Object -Unique)
        }
        $appInfos = @()
        foreach ($port in $procPorts) {
            $info = Get-AppInfo -Port ([int]$port) -Cache $AppInfoCache
            if ($info) {
                $appInfos += $info
            }
        }
        $command = [string]$process.CommandLine
        $strongMatch = (
            $appInfos.Count -gt 0 -or
            $command -match '定时触发任务系统|hzx-scheduler|app\.scheduler|scheduler\.py' -or
            $command -match '(--port\s+6100\b|--port=6100\b)'
        )
        if (-not $strongMatch) {
            continue
        }
        $createdAt = ''
        try {
            $createdAt = [Management.ManagementDateTimeConverter]::ToDateTime($process.CreationDate).ToUniversalTime().ToString('o')
        } catch {
        }
        $instances += [ordered]@{
            key = 'process:{0}:{1}' -f $process.ProcessId, $createdAt
            kind = 'process'
            id = [string]$process.ProcessId
            pid = [int]$process.ProcessId
            name = [string]$process.Name
            executable = [string]$process.ExecutablePath
            running = $true
            state = 'running'
            status = '进程正在运行'
            host_ports = $procPorts
            started_at = $createdAt
            app_info = if ($appInfos.Count -gt 0) { $appInfos[0] } else { $null }
        }
    }
    return $instances
}

function Read-FeishuAuditEvents {
    param(
        [object[]]$Apps,
        [string]$LocalAuditFile
    )
    $lines = @()
    foreach ($app in @($Apps)) {
        if (-not $app.running -or -not $app.name) {
            continue
        }
        try {
            $encoded = @(& docker exec $app.name sh -lc 'tail -n 300 /app/data/feishu-request-audit.jsonl | base64 -w 0' 2>$null)
            if ($LASTEXITCODE -eq 0) {
                $encodedText = (($encoded | ForEach-Object { [string]$_ }) -join '').Trim()
                $decoded = ''
                if ($encodedText) {
                    $decoded = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encodedText))
                }
                foreach ($line in ($decoded -split '\r?\n')) {
                    $lines += [pscustomobject]@{
                        Text = [string]$line
                        SourceKind = 'docker'
                        SourceContainer = [string]$app.name
                    }
                }
            }
        } catch {
        }

        if ($app.working_dir) {
            $candidate = Join-Path ([string]$app.working_dir) 'data\feishu-request-audit.jsonl'
            if (Test-Path -LiteralPath $candidate -PathType Leaf) {
                foreach ($line in @(Get-Content -LiteralPath $candidate -Encoding UTF8 -Tail 300 -ErrorAction SilentlyContinue)) {
                    $lines += [pscustomobject]@{
                        Text = [string]$line
                        SourceKind = 'host'
                        SourceContainer = ''
                    }
                }
            }
        }
    }

    if ($LocalAuditFile -and (Test-Path -LiteralPath $LocalAuditFile -PathType Leaf)) {
        foreach ($line in @(Get-Content -LiteralPath $LocalAuditFile -Encoding UTF8 -Tail 300 -ErrorAction SilentlyContinue)) {
            $lines += [pscustomobject]@{
                Text = [string]$line
                SourceKind = 'local'
                SourceContainer = ''
            }
        }
    }

    $events = @()
    $seen = @{}
    foreach ($line in $lines) {
        $text = ([string]$line.Text).Trim()
        if (-not $text) {
            continue
        }
        try {
            $event = $text | ConvertFrom-Json
            $endpoint = [string]$event.endpoint
            $isWanted = (
                $endpoint -eq '/open-apis/auth/v3/tenant_access_token/internal' -or
                $endpoint -like '/open-apis/im/v1/messages?receive_id_type=*'
            )
            if (-not $isWanted -or -not $event.id) {
                continue
            }
            $key = '{0}|{1}' -f $line.SourceKind, $event.id
            if ($seen.ContainsKey($key)) {
                continue
            }
            $seen[$key] = $true
            $event | Add-Member -NotePropertyName source_kind -NotePropertyValue $line.SourceKind -Force
            $event | Add-Member -NotePropertyName source_container -NotePropertyValue $line.SourceContainer -Force
            $events += $event
        } catch {
        }
    }
    return @($events | Sort-Object -Property called_at | Select-Object -Last 100)
}

function New-MonitorPayload {
    $collectStarted = Get-Date
    $ips = @()
    try {
        $ips = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike '127.*' -and
                $_.IPAddress -notlike '169.254.*'
            } |
            ForEach-Object { [string]$_.IPAddress } |
            Sort-Object -Unique)
    } catch {
    }
    $primaryIp = Get-PrimaryIp -Ips $ips
    if (-not $script:AgentId) {
        $script:AgentId = Get-MachineAgentId -PrimaryIp $primaryIp
    }

    if (-not $Tag -or -not $Tag.Trim()) {
        if ($primaryIp) {
            $effectiveTag = '{0}{1}' -f $NamePrefix, (($primaryIp -split '\.')[-1])
        } else {
            $effectiveTag = '{0}{1}' -f $NamePrefix, $env:COMPUTERNAME
        }
    } else {
        $effectiveTag = $Tag
    }

    $listeners = @(Get-ListenerSnapshot)
    $portProxyRules = Get-PortProxySnapshot
    $appInfoCache = @{}
    $docker = Get-DockerSnapshot -AppInfoCache $appInfoCache
    $feishuRequests = @(Read-FeishuAuditEvents -Apps @($docker.apps) -LocalAuditFile $AuditFile)

    $watchPorts = @($WatchPorts)
    foreach ($port in @($docker.ports)) {
        $watchPorts += [int]$port
    }
    foreach ($listener in $listeners) {
        if ($listener.Port -eq 6100 -or $listener.Port -eq 6111) {
            $watchPorts += [int]$listener.Port
        }
    }
    $watchPorts = @($watchPorts | Where-Object { $_ -gt 0 -and $_ -le 65535 } | Sort-Object -Unique)

    $instances = @()
    $coveredPorts = @{}
    foreach ($app in @($docker.apps)) {
        $instances += $app
        if ($app.running) {
            foreach ($port in @($app.host_ports)) {
                $coveredPorts[[string]$port] = $true
            }
        }
    }

    $processInstances = @(Get-ProcessSnapshot -Listeners $listeners -AppInfoCache $appInfoCache)
    foreach ($processInstance in $processInstances) {
        $instances += $processInstance
        foreach ($port in @($processInstance.host_ports)) {
            $coveredPorts[[string]$port] = $true
        }
    }

    foreach ($port in $watchPorts) {
        $info = Get-AppInfo -Port ([int]$port) -Cache $appInfoCache
        if ($info -and -not $coveredPorts.ContainsKey([string]$port)) {
            $proxyRule = $null
            if ($portProxyRules.ContainsKey([string]$port)) {
                $proxyRule = $portProxyRules[[string]$port]
            }
            $listener = @($listeners | Where-Object { $_.Port -eq [int]$port } | Select-Object -First 1)
            $listenerProcess = ''
            if ($listener.Count -gt 0) {
                try {
                    $listenerProcess = [string](Get-Process -Id $listener[0].Pid -ErrorAction Stop).ProcessName
                } catch {
                }
            }
            if ($proxyRule) {
                $kind = 'portproxy'
                $name = '端口转发'
                $status = '端口 {0} -> {1}:{2}' -f $proxyRule.listen_port, $proxyRule.connect_address, $proxyRule.connect_port
            } else {
                $kind = 'http'
                $name = 'HTTP 指纹'
                $status = '端口响应 HZX app-info'
            }
            $instances += [ordered]@{
                key = 'http:{0}' -f $port
                kind = $kind
                id = [string]$port
                name = $name
                running = $true
                state = 'running'
                status = $status
                host_ports = @([int]$port)
                listener_process = $listenerProcess
                forwarded_to = if ($proxyRule) { '{0}:{1}' -f $proxyRule.connect_address, $proxyRule.connect_port } else { '' }
                started_at = ''
                app_info = $info
            }
            $coveredPorts[[string]$port] = $true
        }
    }

    $appInfos = @()
    foreach ($instance in $instances) {
        if ($instance.app_info) {
            $appInfos += $instance.app_info
        }
    }
    $uniqueAppInfos = @{}
    $appInfoList = @()
    foreach ($appInfoItem in $appInfos) {
        $appInfoKey = '{0}|{1}' -f $appInfoItem.app_name, $appInfoItem.version
        if (-not $uniqueAppInfos.ContainsKey($appInfoKey)) {
            $uniqueAppInfos[$appInfoKey] = $true
            $appInfoList += $appInfoItem
        }
    }
    $appInfos = @($appInfoList)

    $runningInstances = @($instances | Where-Object { $_.running })
    $startedTimes = @($runningInstances | ForEach-Object {
        if ($_.started_at) {
            try { [datetime]$_.started_at } catch { }
        }
    } | Where-Object { $_ } | Sort-Object)
    $runningSince = ''
    if ($startedTimes.Count -gt 0) {
        $runningSince = $startedTimes[0].ToUniversalTime().ToString('o')
    }

    try {
        $osCaption = [string](Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).Caption
    } catch {
        $osCaption = ''
    }
    try {
        $timezoneId = [string](Get-TimeZone -ErrorAction Stop).Id
    } catch {
        $timezoneId = ''
    }

    return [ordered]@{
        type = 'monitor'
        agent_version = $script:AgentVersion
        agent_id = $script:AgentId
        tag = $effectiveTag
        hostname = [string]$env:COMPUTERNAME
        primary_ip = $primaryIp
        ips = $ips
        os = $osCaption
        timezone = $timezoneId
        agent_started_at = $script:StartedAt
        collected_at = (Get-Date).ToUniversalTime().ToString('o')
        heartbeat_interval = $IntervalSeconds
        scan_duration_ms = [int]((Get-Date) - $collectStarted).TotalMilliseconds
        running = ($runningInstances.Count -gt 0)
        running_since = $runningSince
        instances = $instances
        app_info = $appInfos
        bot_accounts = @($docker.bots)
        task_summary = @($docker.task_summary)
        feishu_requests = $feishuRequests
        docker = [ordered]@{
            available = $docker.available
            version = $docker.version
        }
    }
}

function Send-MonitorPayload {
    param($Payload)
    $json = $Payload | ConvertTo-Json -Depth 12 -Compress
    if ($NoSend) {
        return [ordered]@{ ok = $true; dry_run = $true; json = $json }
    }

    $headers = @{}
    if ($Token) {
        $headers['X-Collector-Token'] = $Token
    }
    try {
        $response = Invoke-RestMethod -Method Post -Uri $Collector `
            -ContentType 'application/json; charset=utf-8' `
            -Headers $headers `
            -Body ([Text.Encoding]::UTF8.GetBytes($json)) `
            -TimeoutSec 10 -ErrorAction Stop
        return $response
    } catch {
        throw
    }
}

function Get-AutoStartEnabled {
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    return $null -ne (Get-ItemProperty -Path $runKey -Name 'HZXMonitorTray' -ErrorAction SilentlyContinue)
}

function Set-AutoStart {
    param([bool]$Enable)
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $launch = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}\hzx-monitor-agent.ps1" -Tray -ConfigFile "{0}\config.json"' -f $PSScriptRoot
    if ($Enable) {
        Set-ItemProperty -Path $runKey -Name 'HZXMonitorTray' -Value $launch
    } else {
        Remove-ItemProperty -Path $runKey -Name 'HZXMonitorTray' -ErrorAction SilentlyContinue
    }
}

function Save-TrayConfig {
    try {
        $script:ConfigData['collector'] = $Collector
        $script:ConfigData['interval_seconds'] = $IntervalSeconds
        $script:ConfigData['tag'] = $Tag
        $script:ConfigData['name_prefix'] = $NamePrefix
        $script:ConfigData['watch_ports'] = @($WatchPorts)
        $script:ConfigData['audit_file'] = $AuditFile
        $script:ConfigData['log_file'] = $LogFile
        $script:ConfigData['status_file'] = $StatusFile
        $script:ConfigData['monitor_url'] = $script:MonitorUrl
        $script:ConfigData['enabled'] = [bool]$script:MonitoringEnabled
        if ($Token) {
            $script:ConfigData['token'] = $Token
        }
        $json = $script:ConfigData | ConvertTo-Json -Depth 6
        [IO.File]::WriteAllText($ConfigFile, $json, [Text.UTF8Encoding]::new($false))
    } catch {
        Write-AgentLog ('save config failed: {0}' -f $_.Exception.Message) 'WARN'
    }
}

function Show-TrayBalloon {
    param(
        [string]$Title,
        [string]$Text,
        [System.Windows.Forms.ToolTipIcon]$Icon = [System.Windows.Forms.ToolTipIcon]::Info
    )
    try {
        if ($Text.Length -gt 180) {
            $Text = $Text.Substring(0, 180) + '…'
        }
        $script:notify.ShowBalloonTip(3500, $Title, $Text, $Icon)
    } catch {
    }
}

function Update-TrayText {
    try {
        if (-not $script:MonitoringEnabled) {
            $text = 'HZX任务监控 · 已暂停'
        } elseif (-not $script:LastStatus) {
            $text = 'HZX任务监控 · 正在检测'
        } elseif (-not $script:LastStatus.ok) {
            $text = 'HZX任务监控 · 上报失败'
        } elseif ($script:LastStatus.running) {
            $text = 'HZX任务监控 · 机器人运行中'
        } else {
            $text = 'HZX任务监控 · 未发现机器人'
        }
        if ($text.Length -gt 63) {
            $text = $text.Substring(0, 63)
        }
        $script:notify.Text = $text
    } catch {
    }
}

function Add-TrayMenuItem {
    param(
        [Parameter(Mandatory = $true)]$Items,
        [Parameter(Mandatory = $true)][string]$Text,
        [AllowNull()][scriptblock]$Action,
        [bool]$Enabled = $true
    )
    $item = New-Object System.Windows.Forms.ToolStripMenuItem $Text
    $item.Enabled = $Enabled
    if ($null -ne $Action) {
        $item.add_Click({
            try {
                & $Action
                Rebuild-TrayMenu
                Update-TrayText
            } catch {
                Write-AgentLog ('tray action failed: {0}' -f $_.Exception.Message) 'ERROR'
                Show-TrayBalloon '操作失败' $_.Exception.Message Error
            }
        }.GetNewClosure())
    }
    [void]$Items.Add($item)
    return $item
}

function Start-MonitorCycle {
    param([switch]$Force)
    if (-not $script:MonitoringEnabled -and -not $Force) {
        return
    }
    if ($script:CycleProcess -and -not $script:CycleProcess.HasExited) {
        return
    }
    $script:CycleStartedAt = Get-Date
    $powerShellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $powerShellExe)) {
        $powerShellExe = (Get-Process -Id $PID).Path
    }
    $arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Once -ConfigFile "{1}"' -f $PSCommandPath, $ConfigFile
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $powerShellExe
        $psi.Arguments = $arguments
        $psi.WorkingDirectory = $PSScriptRoot
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $script:CycleProcess = [System.Diagnostics.Process]::Start($psi)
        Write-AgentLog ('tray cycle started pid={0}' -f $script:CycleProcess.Id)
    } catch {
        $script:LastStatus = [pscustomobject]@{ ok = $false; running = $false; error = $_.Exception.Message }
        $script:LastResultTime = Get-Date
        Write-AgentLog ('tray cycle start failed: {0}' -f $_.Exception.Message) 'ERROR'
    }
}

function Complete-MonitorCycle {
    if (-not $script:CycleProcess) {
        return
    }
    $process = $script:CycleProcess
    if (-not $process.HasExited) {
        return
    }
    $stdout = ''
    $stderr = ''
    try {
        $stdout = $process.StandardOutput.ReadToEnd()
        $stderr = $process.StandardError.ReadToEnd()
    } catch {
    }
    $exitCode = $null
    try {
        $exitCode = $process.ExitCode
    } catch {
    }

    $status = $null
    try {
        if ((Test-Path -LiteralPath $StatusFile -PathType Leaf) -and
            (Get-Item -LiteralPath $StatusFile).LastWriteTime -ge $script:CycleStartedAt.AddSeconds(-1)) {
            $statusJson = (Get-Content -Raw -LiteralPath $StatusFile -Encoding UTF8).TrimStart([char]0xFEFF)
            $status = $statusJson | ConvertFrom-Json
        }
    } catch {
        $stderr = ($stderr + "`n" + $_.Exception.Message).Trim()
    }

    $success = ($exitCode -eq 0) -and $status -and $status.ok
    if (-not $status) {
        $status = [pscustomobject]@{
            ok = $false
            running = $false
            error = if ($stderr) { $stderr } elseif ($stdout) { $stdout } else { '子进程未生成状态文件' }
            checked_at = (Get-Date).ToUniversalTime().ToString('o')
        }
    }
    $wasRunning = $script:LastStatus -and $script:LastStatus.running
    $script:LastStatus = $status
    $script:LastResultTime = Get-Date
    $script:NextCycleDue = $script:CycleStartedAt.AddSeconds($IntervalSeconds)
    if ($script:NextCycleDue -lt (Get-Date)) {
        $script:NextCycleDue = Get-Date
    }

    if (-not $success) {
        $errorText = ''
        if ($status.error) { $errorText = [string]$status.error }
        if (-not $errorText) { $errorText = $stderr }
        if (-not $errorText) { $errorText = '采集或上报失败' }
        if ($errorText -ne $script:LastReportedError) {
            $script:LastReportedError = $errorText
            Write-AgentLog ('tray cycle failed: {0}' -f $errorText) 'ERROR'
            Show-TrayBalloon 'HZX 监控上报失败' $errorText Error
        }
    } else {
        $script:LastReportedError = ''
        Write-AgentLog ('tray cycle ok; running={0}, requests={1}' -f [bool]$status.running, $status.request_count)
        if ($null -ne $wasRunning -and -not $wasRunning -and $status.running) {
            Show-TrayBalloon '发现定时任务机器人' ('本机 {0} 正在运行 HZX 调度器' -f $script:LastStatus.tag) Info
        }
        $latest = $status.latest_request
        if ($latest -and $latest.id -and $latest.id -ne $script:LastRequestId) {
            $script:LastRequestId = [string]$latest.id
            try {
                $calledAt = ([datetime]$latest.called_at).ToUniversalTime()
                $ageSeconds = ((Get-Date).ToUniversalTime() - $calledAt).TotalSeconds
            } catch {
                $ageSeconds = 999
            }
            if ($ageSeconds -lt [Math]::Max(60, $IntervalSeconds * 3)) {
                $requestName = if ([string]$latest.endpoint -like '/open-apis/im/v1/messages*') {
                    'messages / chat_id'
                } else {
                    'tenant_access_token'
                }
                $taskName = if ($latest.task_name) { [string]$latest.task_name } else { '未知任务' }
                Show-TrayBalloon '检测到本机飞书请求' ('{0} · {1}' -f $requestName, $taskName) Info
            }
        }
    }
    $process.Dispose()
    $script:CycleProcess = $null
    Update-TrayText
}

function Rebuild-TrayMenu {
    if (-not $script:menu) {
        return
    }
    try {
        $script:menu.Items.Clear()
    } catch {
        return
    }

    $lastTime = if ($script:LastResultTime) { $script:LastResultTime.ToString('HH:mm:ss') } else { '尚未检测' }
    $nextTime = if ($script:MonitoringEnabled -and $script:NextCycleDue) { $script:NextCycleDue.ToString('HH:mm:ss') } else { '-' }
    if (-not $script:LastStatus) {
        $stateText = '正在初始化'
        $botText = '-'
        $requestText = '-'
    } elseif (-not $script:LastStatus.ok) {
        $stateText = '上报异常'
        $botText = if ($script:LastStatus.running) { '运行中' } else { '未发现' }
        $requestText = [string]$script:LastStatus.error
    } else {
        $stateText = '上报正常'
        $botText = if ($script:LastStatus.running) { '运行中' } else { '未发现' }
        $requestText = 'Token {0} · messages {1}' -f $script:LastStatus.token_request_count, $script:LastStatus.message_chat_count
    }
    $displayTag = if ($Tag) {
        $Tag
    } elseif ($script:LastStatus -and $script:LastStatus.tag) {
        [string]$script:LastStatus.tag
    } else {
        $env:COMPUTERNAME
    }

    $null = Add-TrayMenuItem -Items $script:menu.Items -Text ('状态：{0} · {1}' -f $stateText, $lastTime) -Enabled $false
    $machineItem = Add-TrayMenuItem -Items $script:menu.Items -Text ('机器：{0}' -f $displayTag) -Enabled $false
    $machineItem.ToolTipText = ('Agent ID: {0}' -f $script:AgentId)
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text ('HZX 机器人：{0}' -f $botText) -Enabled $false
    $requestDisplay = $requestText
    if ($requestDisplay.Length -gt 45) {
        $requestDisplay = $requestDisplay.Substring(0, 45) + '…'
    }
    $requestItem = Add-TrayMenuItem -Items $script:menu.Items -Text ('关键请求：{0}' -f $requestDisplay) -Enabled $false
    $requestItem.ToolTipText = $requestText
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text ('采集端：{0}' -f $Collector) -Enabled $false
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text ('下次检测：{0}（每 {1} 秒）' -f $nextTime, $IntervalSeconds) -Enabled $false
    $script:menu.ShowItemToolTips = $true
    [void]$script:menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    $null = Add-TrayMenuItem -Items $script:menu.Items -Text '立即检测并上报' -Action {
        $script:NextCycleDue = Get-Date
        Start-MonitorCycle -Force
    }
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text ('自动监控：{0}' -f $(if ($script:MonitoringEnabled) { '已开启' } else { '已暂停' })) -Action {
        $script:MonitoringEnabled = -not $script:MonitoringEnabled
        Save-TrayConfig
        if ($script:MonitoringEnabled) {
            $script:NextCycleDue = Get-Date
        }
    }
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text ('开机自启动：{0}' -f $(if (Get-AutoStartEnabled) { '已开启' } else { '已关闭' })) -Action {
        $enable = -not (Get-AutoStartEnabled)
        Set-AutoStart -Enable $enable
        Show-TrayBalloon '开机自启动' $(if ($enable) { '已开启' } else { '已关闭' }) Info
    }
    [void]$script:menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    $null = Add-TrayMenuItem -Items $script:menu.Items -Text '打开实时监控页面' -Action {
        Start-Process $script:MonitorUrl
    }
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text '打开配置文件' -Action {
        Start-Process notepad.exe -ArgumentList ('"{0}"' -f $ConfigFile)
    }
    $null = Add-TrayMenuItem -Items $script:menu.Items -Text '打开日志文件夹' -Action {
        Start-Process explorer.exe -ArgumentList ('"{0}"' -f (Split-Path -Parent $LogFile))
    }
    [void]$script:menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))

    $null = Add-TrayMenuItem -Items $script:menu.Items -Text '退出托盘' -Action {
        try {
            if ($script:CycleProcess -and -not $script:CycleProcess.HasExited) {
                Stop-Process -Id $script:CycleProcess.Id -Force -ErrorAction SilentlyContinue
            }
        } catch {
        }
        $script:notify.Visible = $false
        [System.Windows.Forms.Application]::Exit()
    }
}

function Start-MonitorTray {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing

    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $mutex = New-Object System.Threading.Mutex($false, "Local\HZXMonitorTray.$sid")
    $acquired = $false
    try {
        $acquired = $mutex.WaitOne(0)
    } catch [System.Threading.AbandonedMutexException] {
        $acquired = $true
    }
    if (-not $acquired) {
        exit 0
    }

    $script:notify = $null
    $script:menu = $null
    $script:CycleProcess = $null
    $script:CycleStartedAt = Get-Date
    $script:NextCycleDue = Get-Date
    $script:LastStatus = $null
    $script:LastResultTime = $null
    $script:LastRunning = $null
    $script:LastRequestId = ''
    $script:LastReportedError = ''
    $iconImage = $null
    $timer = $null

    try {
        New-Item -ItemType Directory -Path (Split-Path -Parent $LogFile) -Force | Out-Null
        $script:notify = New-Object System.Windows.Forms.NotifyIcon
        $iconPath = Join-Path (Join-Path $PSScriptRoot 'assets') 'tray-icon.png'
        try {
            if (Test-Path -LiteralPath $iconPath) {
                $iconImage = [System.Drawing.Image]::FromFile($iconPath)
                $script:notify.Icon = [System.Drawing.Icon]::FromHandle($iconImage.GetHicon())
            }
        } catch {
        }
        if (-not $script:notify.Icon) {
            $script:notify.Icon = [System.Drawing.SystemIcons]::Application
        }
        $script:notify.Text = 'HZX任务监控 · 正在检测'
        $script:notify.Visible = $true
        $script:menu = New-Object System.Windows.Forms.ContextMenuStrip
        $script:notify.ContextMenuStrip = $script:menu

        $timer = New-Object System.Windows.Forms.Timer
        $timer.Interval = 1000
        $timer.add_Tick({
            try {
                if ($script:CycleProcess -and -not $script:CycleProcess.HasExited) {
                    if (((Get-Date) - $script:CycleStartedAt).TotalSeconds -gt 120) {
                        Stop-Process -Id $script:CycleProcess.Id -Force -ErrorAction SilentlyContinue
                        $script:LastStatus = [pscustomobject]@{
                            ok = $false
                            running = $false
                            error = '检测子进程超过 120 秒，已终止'
                        }
                        $script:CycleProcess.Dispose()
                        $script:CycleProcess = $null
                        $script:NextCycleDue = (Get-Date).AddSeconds($IntervalSeconds)
                        Update-TrayText
                    }
                } elseif ($script:CycleProcess) {
                    Complete-MonitorCycle
                } elseif ($script:MonitoringEnabled -and (Get-Date) -ge $script:NextCycleDue) {
                    Start-MonitorCycle
                }
            } catch {
                Write-AgentLog ('tray timer failed: {0}' -f $_.Exception.Message) 'ERROR'
            }
        })
        $script:menu.add_Opening({ Rebuild-TrayMenu })
        $script:notify.add_DoubleClick({ Start-Process $script:MonitorUrl })
        Rebuild-TrayMenu
        $timer.Start()
        $startupTag = if ($Tag) { $Tag } else { $env:COMPUTERNAME }
        Write-AgentLog ('tray started; machine={0}, collector={1}' -f $startupTag, $Collector)
        Show-TrayBalloon 'HZX 任务监控已启动' ('本机别名：{0}' -f $startupTag) Info
        [System.Windows.Forms.Application]::Run()
    } finally {
        if ($timer) {
            try { $timer.Stop(); $timer.Dispose() } catch {}
        }
        try {
            if ($script:CycleProcess -and -not $script:CycleProcess.HasExited) {
                Stop-Process -Id $script:CycleProcess.Id -Force -ErrorAction SilentlyContinue
            }
        } catch {
        }
        if ($script:notify) {
            try { $script:notify.Visible = $false } catch {}
            try { $script:notify.Dispose() } catch {}
        }
        if ($iconImage) {
            try { $iconImage.Dispose() } catch {}
        }
        if ($acquired) {
            try { $mutex.ReleaseMutex() } catch {}
        }
        $mutex.Dispose()
    }
}

if ($Tray) {
    Start-MonitorTray
    exit 0
}

Write-AgentLog ('HZX monitor agent {0} starting; collector={1}, interval={2}s, once={3}' -f $script:AgentVersion, $Collector, $IntervalSeconds, [bool]$Once)
if ($NoSend) {
    Write-AgentLog 'NoSend enabled: payload will only be printed.'
}

$firstCycle = $true
$lastRunning = $null
do {
    $payload = $null
    try {
        $payload = New-MonitorPayload
        $result = Send-MonitorPayload -Payload $payload
        Write-MonitorStatus -Success $true -Payload $payload
        $stateText = if ($payload.running) { 'RUNNING' } else { 'not running' }

        if ($NoSend) {
            Write-Output $result.json
        } else {
            $changed = ($null -eq $lastRunning) -or ($lastRunning -ne [bool]$payload.running)
            if ($changed -or $firstCycle) {
                Write-AgentLog ('heartbeat accepted; machine={0}, ip={1}, state={2}, instances={3}, bots={4}' -f `
                    $payload.tag, $payload.primary_ip, $stateText, @($payload.instances).Count, @($payload.bot_accounts).Count)
            }
        }
        $lastRunning = [bool]$payload.running
        $firstCycle = $false
    } catch {
        Write-MonitorStatus -Success $false -Payload $payload -ErrorMessage $_.Exception.Message
        Write-AgentLog ('heartbeat failed: {0}' -f $_.Exception.Message) 'ERROR'
        if ($Once) {
            exit 1
        }
    }

    if (-not $Once) {
        Start-Sleep -Seconds $IntervalSeconds
    }
} while (-not $Once)

exit 0
