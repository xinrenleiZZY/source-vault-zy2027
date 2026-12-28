param(
    [string]$HostAgentUrl = "http://127.0.0.1:7400",
    [string]$EnvFile = ""
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$systemDir = Join-Path $root "Automatic_Inquiry_System"
if (-not $EnvFile) { $EnvFile = Join-Path $systemDir ".env" }
$kbFile = Join-Path $root "tools\qianniu\knowledge\1688-inquiry-kb.json"
$sopFile = Join-Path $root "tools\qianniu\sop-requirements.json"
$actor = "ai-learning-2026-12-25"

$tokenLine = Get-Content $EnvFile |
    Where-Object { $_ -match "^\s*HOST_AGENT_TOKEN\s*=" } |
    Select-Object -Last 1
if (-not $tokenLine) { throw "HOST_AGENT_TOKEN not found in $EnvFile" }
$agentToken = ($tokenLine -replace "^\s*HOST_AGENT_TOKEN\s*=", "").Trim().Trim('"').Trim("'")
$headers = @{ "X-AIS-Agent-Token" = $agentToken }

function Invoke-KbApi {
    param(
        [Parameter(Mandatory = $true)][string]$Method,
        [Parameter(Mandatory = $true)][string]$Path,
        [object]$Body = $null
    )
    $requestArgs = @{
        Method = $Method
        Uri = $HostAgentUrl.TrimEnd("/") + $Path
        Headers = $headers
        TimeoutSec = 30
    }
    if ($null -ne $Body) {
        $requestArgs.ContentType = "application/json; charset=utf-8"
        $requestArgs.Body = $Body | ConvertTo-Json -Depth 30 -Compress
    }
    Invoke-RestMethod @requestArgs
}

function Get-Revision {
    (Invoke-KbApi -Method Get -Path "/knowledge/catalog?include_archived=true").state.draft_revision
}

$kb = Get-Content -Raw $kbFile | ConvertFrom-Json -AsHashtable
$sop = Get-Content -Raw $sopFile | ConvertFrom-Json -AsHashtable
$catalog = Invoke-KbApi -Method Get -Path "/knowledge/catalog?include_archived=true"
$byId = @{}
foreach ($rule in $catalog.rules) { $byId[[string]$rule.id] = $rule }
$revision = [int]$catalog.state.draft_revision

function Save-Rule {
    param([hashtable]$Rule, [bool]$Create)
    $ruleId = [string]$Rule.id
    $payload = if ($Create) {
        @{} + $Rule
    } else {
        $existing = $byId[$ruleId]
        if (-not $existing) { throw "Existing rule not found: $ruleId" }
        $existing | ConvertTo-Json -Depth 30 | ConvertFrom-Json -AsHashtable
    }
    if ($Create -and -not $payload.ContainsKey("kind")) {
        $payload["kind"] = "redline"
    }
    foreach ($key in @(
        "kind", "intent", "match_any", "action", "risk_level",
        "required_slots", "template", "reason", "max_auto_replies",
        "on_missing", "on_repeat", "exact_template_only", "priority",
        "sort_order"
    )) {
        if ($Rule.ContainsKey($key)) { $payload[$key] = $Rule[$key] }
    }
    $payload.Remove("hit_count")
    $body = @{
        rule = $payload
        actor = $actor
        expected_revision = $revision
    }
    if ($Create) {
        Invoke-KbApi -Method Post -Path "/knowledge/rules" -Body $body | Out-Null
    } else {
        $encoded = [uri]::EscapeDataString($ruleId)
        Invoke-KbApi -Method Put -Path "/knowledge/rules/$encoded" -Body $body | Out-Null
    }
    $script:revision += 1
}

foreach ($rule in @($kb.redlines)) {
    if (-not $byId.ContainsKey([string]$rule.id)) {
        Save-Rule -Rule $rule -Create $true
    }
}
foreach ($ruleId in @("FAQ_ALTERNATIVE", "FAQ_REFUSAL")) {
    $sourceRule = @($kb.faq_rules) | Where-Object { $_.id -eq $ruleId } | Select-Object -First 1
    if (-not $sourceRule) { throw "Source rule not found: $ruleId" }
    Save-Rule -Rule $sourceRule -Create $false
}

function Save-Section {
    param(
        [string]$Section,
        [string]$ItemKey,
        [object]$Value,
        [int]$SortOrder
    )
    $encodedSection = [uri]::EscapeDataString($Section)
    $encodedItem = [uri]::EscapeDataString($ItemKey)
    $body = @{
        value = $Value
        sort_order = $SortOrder
        actor = $actor
        expected_revision = $revision
    }
    Invoke-KbApi -Method Put `
        -Path "/knowledge/sections/$encodedSection/$encodedItem" `
        -Body $body | Out-Null
    $script:revision += 1
}

for ($i = 3; $i -lt @($kb.principles).Count; $i++) {
    Save-Section -Section "principle" -ItemKey ("principle-{0}" -f ($i + 1)) `
        -Value $kb.principles[$i] -SortOrder ($i * 10)
}
for ($i = 6; $i -lt @($kb.parsing_rules).Count; $i++) {
    Save-Section -Section "parsing_rule" -ItemKey ("parsing_rule-{0}" -f ($i + 1)) `
        -Value $kb.parsing_rules[$i] -SortOrder ($i * 10)
}
foreach ($entry in $kb.field_mappings.GetEnumerator()) {
    Save-Section -Section "field_mapping" -ItemKey ([string]$entry.Key) `
        -Value $entry.Value -SortOrder 0
}

$updatedJudgment = @{}
foreach ($rule in @($sop.judgment_rules)) { $updatedJudgment[[string]$rule.id] = $rule }
foreach ($ruleId in @("R5", "R9", "R10", "R11", "R12", "R13", "R14")) {
    $rule = $updatedJudgment[$ruleId]
    $index = -1
    for ($i = 0; $i -lt @($sop.judgment_rules).Count; $i++) {
        if ($sop.judgment_rules[$i].id -eq $ruleId) { $index = $i; break }
    }
    Save-Section -Section "sop_judgment_rule" -ItemKey $ruleId `
        -Value $rule -SortOrder ($index * 10)
}
foreach ($ruleId in @("E1", "E3")) {
    $rule = @($sop.exceptions) | Where-Object { $_.id -eq $ruleId } | Select-Object -First 1
    $index = if ($ruleId -eq "E1") { 0 } else { 2 }
    Save-Section -Section "sop_exception" -ItemKey $ruleId `
        -Value $rule -SortOrder ($index * 10)
}
Save-Section -Section "sop_evidence_rule" -ItemKey "evidence_rule" `
    -Value $sop.evidence_rule -SortOrder 0
Save-Section -Section "sop_meta" -ItemKey "updated" `
    -Value $sop.updated -SortOrder 0
Save-Section -Section "sop_meta" -ItemKey "version" `
    -Value $sop.version -SortOrder 0
Save-Section -Section "kb_meta" -ItemKey "version" `
    -Value "2026.12.25-learning" -SortOrder 0

$after = Invoke-KbApi -Method Get -Path "/knowledge/catalog?include_archived=true"
if ([int]$after.state.draft_revision -ne $revision) {
    throw "Draft revision mismatch: expected $revision, got $($after.state.draft_revision)"
}
[pscustomobject]@{
    draft_revision = $after.state.draft_revision
    rules = @($after.rules).Count
    faq_rules = @($after.rules | Where-Object { $_.kind -eq "faq" -and -not $_.archived }).Count
    redlines = @($after.rules | Where-Object { $_.kind -eq "redline" -and -not $_.archived }).Count
    sections = @($after.sections).Count
    pending = @($after.pending).Count
    actor = $actor
} | Format-List
