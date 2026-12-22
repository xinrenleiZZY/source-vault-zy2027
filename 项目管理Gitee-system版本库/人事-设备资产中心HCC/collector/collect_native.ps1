$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'

function Text-Value($value) {
    if ($null -eq $value) { return '' }
    return ([string]$value).Trim()
}

function Monitor-Id($values) {
    if ($null -eq $values) { return '' }
    $chars = foreach ($value in @($values)) {
        if ([int]$value -gt 0) { [char][int]$value }
    }
    return (-join $chars).Trim([char]0).Trim()
}

$computer = Get-CimInstance Win32_ComputerSystem
$operatingSystem = Get-CimInstance Win32_OperatingSystem
$processors = @(Get-CimInstance Win32_Processor)
$board = Get-CimInstance Win32_BaseBoard
$product = Get-CimInstance Win32_ComputerSystemProduct
$bios = Get-CimInstance Win32_BIOS
$memorySticks = @(Get-CimInstance Win32_PhysicalMemory)
$videoControllers = @(Get-CimInstance Win32_VideoController)
$diskDrives = @(Get-CimInstance Win32_DiskDrive)
$physicalDisks = @(Get-PhysicalDisk)
$batteries = @(Get-CimInstance Win32_Battery)

$monitorIds = @()
try {
    $monitorIds = @(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID)
} catch {}
$displayParams = @()
try {
    $displayParams = @(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBasicDisplayParams)
} catch {}

$monitors = @()
foreach ($monitor in $monitorIds) {
    $size = $null
    try {
        $params = $displayParams | Where-Object { $_.InstanceName -eq $monitor.InstanceName } |
            Select-Object -First 1
        if ($params -and $params.MaxHorizontalImageSize -gt 0 -and $params.MaxVerticalImageSize -gt 0) {
            $diagonalCm = [Math]::Sqrt(
                [Math]::Pow([double]$params.MaxHorizontalImageSize, 2) +
                [Math]::Pow([double]$params.MaxVerticalImageSize, 2)
            )
            $size = [Math]::Round($diagonalCm / 2.54, 1)
        }
    } catch {}
    $monitors += [ordered]@{
        Manufacturer = Monitor-Id $monitor.ManufacturerName
        Name         = Monitor-Id $monitor.UserFriendlyName
        ProductCode  = Monitor-Id $monitor.ProductCodeID
        Serial       = Monitor-Id $monitor.SerialNumberID
        Year         = $monitor.YearOfManufacture
        SizeInch     = $size
        InstanceName = Text-Value $monitor.InstanceName
    }
}

$addressItems = @()
$dnsItems = @()
$gatewayItems = @()
$macItems = @()
try {
    $configs = @(Get-NetIPConfiguration | Where-Object {
        $_.NetAdapter -and $_.NetAdapter.Status -eq 'Up' -and $_.IPv4Address
    })
    foreach ($config in $configs) {
        foreach ($address in @($config.IPv4Address)) {
            if ($address.IPAddress -and $address.IPAddress -notmatch '^(127\.|::1$)') {
                $addressItems += [ordered]@{
                    Adapter   = Text-Value $config.InterfaceAlias
                    IP        = Text-Value $address.IPAddress
                    PrefixLen = $address.PrefixLength
                    Family    = if ($address.AddressFamily -eq 2) { 'IPv4' } else { 'IPv6' }
                }
            }
        }
        foreach ($dns in @($config.DNSServer | Where-Object { $_.AddressFamily -eq 2 })) {
            if ($dns.ServerAddresses) {
                foreach ($server in @($dns.ServerAddresses)) {
                    if ($server) { $dnsItems += [string]$server }
                }
            }
        }
        foreach ($gateway in @($config.IPv4DefaultGateway)) {
            if ($gateway.NextHop) { $gatewayItems += [string]$gateway.NextHop }
        }
        if ($config.NetAdapter.MacAddress) {
            $macItems += [ordered]@{
                Adapter = Text-Value $config.InterfaceAlias
                MAC     = Text-Value $config.NetAdapter.MacAddress
            }
        }
    }
} catch {}

$wifiSsid = ''
try {
    $wifiLine = netsh wlan show interfaces | Select-String -Pattern '^\s*SSID\s*:\s*(.+)$' |
        Select-Object -First 1
    if ($wifiLine) { $wifiSsid = $wifiLine.Matches[0].Groups[1].Value.Trim() }
} catch {}

$chassis = Get-CimInstance Win32_SystemEnclosure | Select-Object -First 1
$isLaptop = $batteries.Count -gt 0 -or ($chassis.ChassisTypes -contains 9) -or
            ($chassis.ChassisTypes -contains 10) -or ($chassis.ChassisTypes -contains 14)

$computerType = if ($isLaptop) { 'laptop' } else { 'desktop' }
$currentUser = Text-Value $computer.UserName
if (-not $currentUser) { $currentUser = "$env:USERDOMAIN\$env:USERNAME" }

$data = [ordered]@{
    SchemaVersion = 2
    CollectedAt   = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    Computer      = [ordered]@{
        Name          = Text-Value $computer.Name
        Manufacturer  = Text-Value $computer.Manufacturer
        Model         = Text-Value $computer.Model
        Type          = $computerType
        CurrentUser   = $currentUser
        TotalMemoryGB = if ($computer.TotalPhysicalMemory) {
            [Math]::Round([double]$computer.TotalPhysicalMemory / 1GB, 1)
        } else { 0 }
    }
    OperatingSystem = [ordered]@{
        Caption   = Text-Value $operatingSystem.Caption
        Version   = Text-Value $operatingSystem.Version
        Build     = Text-Value $operatingSystem.BuildNumber
        InstallAt = Text-Value $operatingSystem.InstallDate
    }
    Processors = @($processors | ForEach-Object {
        [ordered]@{
            Name          = Text-Value $_.Name
            Cores         = $_.NumberOfCores
            Threads       = $_.NumberOfLogicalProcessors
            MaxClockMHz   = $_.MaxClockSpeed
            Manufacturer  = Text-Value $_.Manufacturer
        }
    })
    Board = [ordered]@{
        Manufacturer = Text-Value $board.Manufacturer
        Product      = Text-Value $board.Product
        Serial       = Text-Value $board.SerialNumber
        Version      = Text-Value $board.Version
    }
    Bios = [ordered]@{
        Manufacturer = Text-Value $bios.Manufacturer
        Version      = Text-Value $bios.SMBIOSBIOSVersion
        ReleaseDate  = Text-Value $bios.ReleaseDate
    }
    SystemIdentity = [ordered]@{
        UUID        = Text-Value $product.UUID
        Serial      = Text-Value $product.IdentifyingNumber
        BoardSerial = Text-Value $board.SerialNumber
        Manufacturer = Text-Value $product.Vendor
        Model       = Text-Value $product.Name
    }
    Memory = @($memorySticks | ForEach-Object {
        [ordered]@{
            Manufacturer = Text-Value $_.Manufacturer
            PartNumber   = Text-Value $_.PartNumber
            Serial       = Text-Value $_.SerialNumber
            CapacityGB   = if ($_.Capacity) { [Math]::Round([double]$_.Capacity / 1GB, 1) } else { 0 }
            SpeedMHz     = if ($_.ConfiguredClockSpeed) { $_.ConfiguredClockSpeed } else { $_.Speed }
            SMBIOSType   = $_.SMBIOSMemoryType
            Slot         = Text-Value $_.DeviceLocator
        }
    })
    GPUs = @($videoControllers | ForEach-Object {
        [ordered]@{
            Name      = Text-Value $_.Name
            Vendor    = Text-Value $_.AdapterCompatibility
            VideoRAMGB = if ($_.AdapterRAM -and $_.AdapterRAM -gt 0) {
                [Math]::Round([double]$_.AdapterRAM / 1GB, 1)
            } else { 0 }
            Driver    = Text-Value $_.DriverVersion
            Status    = Text-Value $_.Status
        }
    })
    Monitors = $monitors
    Disks = @($diskDrives | ForEach-Object {
        $diskSerial = Text-Value $_.SerialNumber
        $physical = $physicalDisks | Where-Object {
            $diskSerial -and (Text-Value $_.SerialNumber) -eq $diskSerial
        } | Select-Object -First 1
        [ordered]@{
            Model       = Text-Value $_.Model
            Serial      = Text-Value $_.SerialNumber
            SizeGB      = if ($_.Size) { [Math]::Round([double]$_.Size / 1GB, 0) } else { 0 }
            MediaType   = Text-Value $_.MediaType
            Interface   = Text-Value $_.InterfaceType
            Health      = Text-Value $physical.HealthStatus
            Status      = Text-Value $_.Status
        }
    })
    Network = [ordered]@{
        Addresses = $addressItems
        Gateways  = @($gatewayItems | Select-Object -Unique)
        DNS       = @($dnsItems | Select-Object -Unique)
        MACs      = $macItems
        WiFiSSID  = $wifiSsid
    }
}

$json = $data | ConvertTo-Json -Depth 10 -Compress
$bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
[Convert]::ToBase64String($bytes)
