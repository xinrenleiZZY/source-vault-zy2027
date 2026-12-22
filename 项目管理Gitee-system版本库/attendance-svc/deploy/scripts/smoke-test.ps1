param(
    [string]$BaseUrl = "http://127.0.0.1:7800"
)

$ErrorActionPreference = "Stop"
$BaseUrl = $BaseUrl.TrimEnd("/")

$web = Invoke-RestMethod -Uri "$BaseUrl/api/health" -TimeoutSec 10
$api = Invoke-RestMethod -Uri "$BaseUrl/api/hr-attendance/health" -TimeoutSec 10
if ($web.status -ne "ok" -or $api.status -ne "ok" -or $api.database -ne "up") {
    throw "Health check failed"
}

$anonymous = Invoke-WebRequest -Uri "$BaseUrl/api/hr-attendance/companies" `
    -SkipHttpErrorCheck -TimeoutSec 10
if ($anonymous.StatusCode -ne 401) {
    throw "Anonymous business request returned HTTP $($anonymous.StatusCode)"
}

foreach ($port in @(7801, 7802)) {
    if (Test-NetConnection -ComputerName 127.0.0.1 -Port $port `
            -InformationLevel Quiet -WarningAction SilentlyContinue) {
        throw "Internal port $port is exposed on the host"
    }
}

"smoke=ok web=$($web.status) api=$($api.status) database=$($api.database)"
