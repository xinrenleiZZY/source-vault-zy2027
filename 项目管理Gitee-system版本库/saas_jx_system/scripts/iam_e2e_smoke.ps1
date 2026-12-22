param(
    [string]$BaseUrl = "http://127.0.0.1:16991",
    [Parameter(Mandatory = $true)][string]$AdminUsername,
    [Parameter(Mandatory = $true)][string]$AdminPassword,
    [string]$GuestUsername = "",
    [string]$GuestPassword = "GuestTest2026!"
)

$ErrorActionPreference = "Stop"
if (-not $GuestUsername) {
    $GuestUsername = "guest_smoke_$(Get-Date -Format 'yyyyMMddHHmmss')"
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
    $selection = Invoke-Api -Method POST -Path "/api/v1/iam/auth/select-tenant" -Body @{
        ticket = $login.tenant_ticket
        tenant_id = 1
    } -Session $adminSession
    $login = $selection
}

$adminToken = $login.access_token
$me = Invoke-Api -Method GET -Path "/api/auth/me" -Session $adminSession -Token $adminToken
Assert-True ($me.membership_type -eq "employee") "admin membership must be employee"
Assert-True (($me.permissions -contains "*") -or ($me.permissions -contains "portal:app:read")) "admin permissions missing"

$tenants = Invoke-Api -Method GET -Path "/api/v1/iam/auth/me/tenants" -Session $adminSession -Token $adminToken
Assert-True ($tenants.total -ge 2) "admin must have two tenant memberships"

$tenant1Apps = Invoke-Api -Method GET -Path "/api/apps" -Session $adminSession -Token $adminToken
Assert-True ($tenant1Apps.Count -gt 0) "tenant 1 applications must remain visible"
Assert-True (($tenant1Apps | Where-Object { $_.tenant_id -ne 1 }).Count -eq 0) "tenant 1 app query leaked another tenant"

$allApps = Invoke-Api -Method GET -Path "/api/apps/all" -Session $adminSession -Token $adminToken
Assert-True (($allApps | Where-Object { -not $_.PSObject.Properties["iam_role_ids"] }).Count -eq 0) "admin app payload must include the IAM role ID field"

$switch2 = Invoke-Api -Method POST -Path "/api/v1/iam/auth/switch-tenant" -Body @{
    tenant_id = 2
} -Session $adminSession -Token $adminToken
$tenant2Token = $switch2.access_token
$tenant2Apps = Invoke-Api -Method GET -Path "/api/apps" -Session $adminSession -Token $tenant2Token
Assert-True ($tenant2Apps.Count -eq 1) "tenant 2 must expose exactly one smoke application"
Assert-True ($tenant2Apps[0].tenant_id -eq 2) "tenant 2 app context is incorrect"
$tenant2Vms = Invoke-Api -Method GET -Path "/api/vms/all" -Session $adminSession -Token $tenant2Token
Assert-True (@($tenant2Vms | Where-Object { $_.tenant_id -eq 2 }).Count -eq 1) "tenant 2 VM missing"

$switchBack = Invoke-Api -Method POST -Path "/api/v1/iam/auth/switch-tenant" -Body @{
    tenant_id = 1
} -Session $adminSession -Token $tenant2Token
$adminToken = $switchBack.access_token
$tenant1Vms = Invoke-Api -Method GET -Path "/api/vms/all" -Session $adminSession -Token $adminToken
Assert-True (@($tenant1Vms | Where-Object { $_.tenant_id -eq 2 }).Count -eq 0) "tenant 1 VM query leaked tenant 2 data"

$guestSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$check = Invoke-Api -Method GET -Path "/api/auth/check-username?username=$GuestUsername" -Session $guestSession
if (-not $check.available) {
    throw "Guest smoke username already exists: $GuestUsername"
}
$guestLogin = Invoke-Api -Method POST -Path "/api/auth/register" -Body @{
    username = $GuestUsername
    password = $GuestPassword
    display_name = "迁移测试访客"
    tenant_code = "hzxjt"
} -Session $guestSession
$guestToken = $guestLogin.access_token
$guestMe = Invoke-Api -Method GET -Path "/api/auth/me" -Session $guestSession -Token $guestToken
Assert-True ($guestMe.membership_type -eq "guest") "new registration must be guest"
Assert-True ($guestMe.roles -contains "guest") "new registration must have guest role"
Assert-True (-not ($guestMe.permissions -contains "portal:vm:connect")) "guest must not connect to VMs"

$options = Invoke-Api -Method GET -Path "/api/v1/iam/account-upgrade/options" -Session $guestSession -Token $guestToken
Assert-True ($options.can_request) "guest must be able to request an upgrade"
Assert-True ($options.approver_count -ge 1) "approval pool must not be empty"

$upgradeRequest = Invoke-Api -Method POST -Path "/api/v1/iam/account-upgrade/requests" -Body @{
    requested_membership_type = "employee"
    reason = "P1-P4 automated smoke test"
} -Session $guestSession -Token $guestToken
Assert-True ($upgradeRequest.status -eq "pending") "upgrade request must be pending"
Assert-True ($null -ne $upgradeRequest.assigned_approver_user_id) "upgrade request must include assigned approver"

$queue = Invoke-Api -Method GET -Path "/api/v1/iam/account-upgrade/requests?status=pending" -Session $adminSession -Token $adminToken
Assert-True (@($queue.items | Where-Object { $_.id -eq $upgradeRequest.id }).Count -eq 1) "assigned request missing from admin queue"
$decision = Invoke-Api -Method POST -Path "/api/v1/iam/account-upgrade/requests/$($upgradeRequest.id)/decision" -Body @{
    approved = $true
    comment = "smoke approved"
} -Session $adminSession -Token $adminToken
Assert-True ($decision.status -eq "approved") "upgrade approval failed"

$guestRelogin = Invoke-Api -Method POST -Path "/api/v1/iam/auth/login" -Body @{
    username = $GuestUsername
    password = $GuestPassword
} -Session $guestSession
if ($guestRelogin.requires_tenant_selection) {
    $guestRelogin = Invoke-Api -Method POST -Path "/api/v1/iam/auth/select-tenant" -Body @{
        ticket = $guestRelogin.tenant_ticket
        tenant_id = 1
    } -Session $guestSession
}
$guestAfter = Invoke-Api -Method GET -Path "/api/auth/me" -Session $guestSession -Token $guestRelogin.access_token
Assert-True ($guestAfter.membership_type -eq "employee") "approved guest must become employee"
Assert-True ($guestAfter.roles -contains "user") "approved employee must receive user role"
Assert-True (-not ($guestAfter.roles -contains "guest")) "approved employee must lose guest role"

$suffix = Get-Date -Format "HHmmss"
$roleA = Invoke-Api -Method POST -Path "/api/v1/iam/roles" -Body @{
    role_code = "smoke_a_$suffix"
    role_name = "Smoke A $suffix"
    role_type = "custom"
    scope_level = "tenant"
} -Session $adminSession -Token $adminToken
$roleB = Invoke-Api -Method POST -Path "/api/v1/iam/roles" -Body @{
    role_code = "smoke_b_$suffix"
    role_name = "Smoke B $suffix"
    role_type = "custom"
    scope_level = "tenant"
} -Session $adminSession -Token $adminToken
Invoke-Api -Method PUT -Path "/api/v1/iam/roles/$($roleA.id)/inherits" -Body @{
    inherits_role_ids = @($roleB.id)
} -Session $adminSession -Token $adminToken | Out-Null
$refreshed = Invoke-Api -Method POST -Path "/api/v1/iam/auth/refresh" -Session $adminSession
$adminToken = $refreshed.access_token
$cycleRejected = $false
try {
    Invoke-Api -Method PUT -Path "/api/v1/iam/roles/$($roleB.id)/inherits" -Body @{
        inherits_role_ids = @($roleA.id)
    } -Session $adminSession -Token $adminToken | Out-Null
} catch {
    if ($_.Exception.Response.StatusCode.value__ -eq 400) {
        $cycleRejected = $true
    } else {
        throw
    }
}
Assert-True $cycleRejected "role inheritance cycle must be rejected"
$effective = Invoke-Api -Method GET -Path "/api/v1/iam/roles/$($roleA.id)/effective-permissions" -Session $adminSession -Token $adminToken
Assert-True ($effective.inherited -contains "portal:app:read") "business role did not inherit user portal:app:read"

[pscustomobject]@{
    AdminTenantCount = $tenants.total
    Tenant1Apps = @($tenant1Apps).Count
    Tenant2Apps = @($tenant2Apps).Count
    Tenant2Vms = @($tenant2Vms).Count
    GuestApprovedAs = $guestAfter.membership_type
    GuestRoles = ($guestAfter.roles -join ",")
    AssignedApprover = $upgradeRequest.assigned_approver_name
    CycleRejected = $cycleRejected
    InheritedAppRead = ($effective.inherited -contains "portal:app:read")
} | Format-List
