[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

. (Join-Path $PSScriptRoot "_process_helpers.ps1")
$procGroups = Get-TopProcessGroups
[PSCustomObject]@{
    top_ram = $procGroups.top_ram
    top_cpu = $procGroups.top_cpu
} | ConvertTo-Json -Depth 4 -Compress
