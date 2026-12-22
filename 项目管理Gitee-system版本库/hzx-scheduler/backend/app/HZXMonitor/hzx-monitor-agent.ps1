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
    [string]$AuditFile = ''
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$script:AgentVersion = '1.1.0'
$script:StartedAt = (Get-Date).ToUniversalTime().ToString('o')
$script:AgentId = ''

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

Write-AgentLog ('HZX monitor agent {0} starting; collector={1}, interval={2}s, once={3}' -f $script:AgentVersion, $Collector, $IntervalSeconds, [bool]$Once)
if ($NoSend) {
    Write-AgentLog 'NoSend enabled: payload will only be printed.'
}

$firstCycle = $true
$lastRunning = $null
do {
    try {
        $payload = New-MonitorPayload
        $result = Send-MonitorPayload -Payload $payload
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
