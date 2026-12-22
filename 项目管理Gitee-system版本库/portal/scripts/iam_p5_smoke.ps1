param(
    [string]$BaseUrl = "http://127.0.0.1:16992",
    [Parameter(Mandatory = $true)][string]$AdminUsername,
    [Parameter(Mandatory = $true)][string]$AdminPassword,
    [string]$GuestUsername = "",
    [string]$GuestPassword = "GuestP5Test2026!"
)

$ErrorActionPreference = "Stop"
if (-not $GuestUsername) {
    $GuestUsername = "guest_p5_$(Get-Date -Format 'yyyyMMddHHmmss')"
}

function Invoke-Api {
    param(
        [string]$Method,
        [string]$Path,
        $Body,
        [Microsoft.PowerShell.Commands.WebRequestSession]$Session,
        [string]$Token
    )
    $params = @{
        Method = $Method
        Uri = "$BaseUrl$Path"
        WebSession = $Session
        ContentType = "application/json"
    }
    if ($null -ne $Body) {
        $params.Body = ($Body | ConvertTo-Json -Depth 12 -Compress)
    }
    if ($Token) {
        $params.Headers = @{ Authorization = "Bearer $Token" }
    }
    Invoke-RestMethod @params
}

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) {
        throw "ASSERTION FAILED: $Message"
    }
}

$adminSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$login = Invoke-Api -Method POST -Path "/api/v1/iam/auth/login" -Body @{
    username = $AdminUsername
    password = $AdminPassword
} -Session $adminSession
if ($login.requires_tenant_selection) {
    $login = Invoke-Api -Method POST -Path "/api/v1/iam/auth/select-tenant" -Body @{
        ticket = $login.tenant_ticket
        tenant_id = 1
    } -Session $adminSession
}
$adminToken = $login.access_token

$users = Invoke-Api -Method GET -Path "/api/users?page=1&page_size=20" -Session $adminSession -Token $adminToken
Assert-True ($users.total -eq 33) "user management API must return 33 users"
Assert-True (@($users.items).Count -eq 20) "user management first page must contain 20 users"

$guestSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$guestLogin = Invoke-Api -Method POST -Path "/api/auth/register" -Body @{
    username = $GuestUsername
    password = $GuestPassword
    display_name = "P5 guest"
    tenant_code = "hzxjt"
} -Session $guestSession
$guestToken = $guestLogin.access_token

$title = "P5 announcement $GuestUsername"
$sent = Invoke-Api -Method POST -Path "/api/v1/iam/notifications/send" -Body @{
    title = $title
    content = "Tenant scoped announcement smoke"
    type = "info"
    href = "/settings"
    audience_type = "tenant_members"
    user_ids = @()
} -Session $adminSession -Token $adminToken
Assert-True ($sent.recipient_count -ge 32) "tenant announcement recipient count is too low"

$guestInbox = Invoke-Api -Method GET -Path "/api/notifications" -Session $guestSession -Token $guestToken
$guestItem = @($guestInbox.items | Where-Object { $_.title -eq $title })
Assert-True ($guestItem.Count -eq 1) "guest did not receive tenant announcement"
Invoke-Api -Method POST -Path "/api/notifications/$($guestItem[0].id)/acknowledge" -Body @{} -Session $guestSession -Token $guestToken | Out-Null

$sentList = Invoke-Api -Method GET -Path "/api/v1/iam/notifications/sent" -Session $adminSession -Token $adminToken
Assert-True (@($sentList.items | Where-Object { $_.title -eq $title }).Count -eq 1) "sent announcement history missing"

$switch = Invoke-Api -Method POST -Path "/api/v1/iam/auth/switch-tenant" -Body @{
    tenant_id = 2
} -Session $adminSession -Token $adminToken
$tenant2Token = $switch.access_token
$tenant2Inbox = Invoke-Api -Method GET -Path "/api/notifications" -Session $adminSession -Token $tenant2Token
Assert-True (@($tenant2Inbox.items | Where-Object { $_.title -eq $title }).Count -eq 0) "tenant 2 inbox leaked tenant 1 announcement"

[pscustomobject]@{
    UserManagementTotal = $users.total
    UserManagementPageCount = @($users.items).Count
    AnnouncementRecipients = $sent.recipient_count
    GuestReceived = $guestItem.Count
    Tenant2LeakedAnnouncement = @($tenant2Inbox.items | Where-Object { $_.title -eq $title }).Count
} | Format-List
