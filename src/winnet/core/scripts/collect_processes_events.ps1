param(
    [int]$Hours = 48
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

. (Join-Path $PSScriptRoot "_process_helpers.ps1")
$procGroups = Get-TopProcessGroups

$since = (Get-Date).AddHours(-$Hours)
$events = @()
try {
    $rawEv = Get-WinEvent -FilterHashtable @{LogName=@('System','Application'); Level=@(1,2); StartTime=$since} -MaxEvents 25 -ErrorAction Stop
    $events = @($rawEv | ForEach-Object {
        $fullMsg = if ($_.Message) { $_.Message.Trim() } else { "No message details available from Windows Event Log." }
        if ($fullMsg.Length -gt 6000) { $fullMsg = $fullMsg.Substring(0, 5997) + "..." }
        $shortMsg = ($fullMsg -replace '\s+', ' ').Trim()
        if ($shortMsg.Length -gt 180) { $shortMsg = $shortMsg.Substring(0, 177) + "..." }
        $userStr = ""
        if ($_.UserId) {
            try { $userStr = $_.UserId.Translate([System.Security.Principal.NTAccount]).Value } catch { $userStr = [string]$_.UserId }
        }
        [PSCustomObject]@{
            time = $_.TimeCreated.ToString("yyyy-MM-dd HH:mm")
            time_full = $_.TimeCreated.ToString("yyyy-MM-dd HH:mm:ss")
            log = $_.LogName
            level = if ($_.Level -eq 1) { "CRITICAL" } else { "ERROR" }
            source = $_.ProviderName
            event_id = $_.Id
            record_id = if ($_.RecordId) { [int64]$_.RecordId } else { 0 }
            task = if ($_.TaskDisplayName) { [string]$_.TaskDisplayName } else { "" }
            opcode = if ($_.OpcodeDisplayName) { [string]$_.OpcodeDisplayName } else { "" }
            process_id = if ($_.ProcessId) { [int]$_.ProcessId } else { 0 }
            thread_id = if ($_.ThreadId) { [int]$_.ThreadId } else { 0 }
            user = $userStr
            machine = if ($_.MachineName) { [string]$_.MachineName } else { "" }
            message = $shortMsg
            full_message = $fullMsg
        }
    })
} catch {}

[PSCustomObject]@{
    top_ram = $procGroups.top_ram
    top_cpu = $procGroups.top_cpu
    event_errors = $events
} | ConvertTo-Json -Depth 4 -Compress
