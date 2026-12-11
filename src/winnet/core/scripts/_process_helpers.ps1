function Get-TopProcessGroups {
    $procPaths = @{}
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.ExecutablePath) { $procPaths[$_.ProcessId] = $_.ExecutablePath }
    }
    $procs = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -ne 'Idle' }

    # Group processes by executable name so multi-process apps aggregate RAM and CPU usage
    $grouped = @($procs | Group-Object -Property ProcessName | ForEach-Object {
        $items = $_.Group
        $sumRam = ($items | Measure-Object -Property WorkingSet64 -Sum).Sum
        $sumCpu = ($items | Measure-Object -Property CPU -Sum).Sum
        $lead = $items | Sort-Object WorkingSet64 -Descending | Select-Object -First 1
        $ep = ""
        foreach ($it in $items) {
            if ($procPaths.ContainsKey($it.Id) -and $procPaths[$it.Id]) { $ep = $procPaths[$it.Id]; break }
        }
        if (-not $ep -and $lead) { try { $ep = $lead.MainModule.FileName } catch {} }
        [PSCustomObject]@{
            name = $_.Name
            pid = if ($lead) { $lead.Id } else { 0 }
            proc_count = $_.Count
            ram_mb = [math]::Round([double]$sumRam / 1MB, 1)
            cpu_s = [math]::Round([double]$sumCpu, 1)
            exe_path = if ($ep) { [string]$ep } else { "" }
        }
    })

    function Enrich-App($g) {
        $fdesc = ""
        $pname = ""
        $ep = $g.exe_path
        if ($ep -and (Test-Path -LiteralPath $ep -ErrorAction SilentlyContinue)) {
            try {
                $vi = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($ep)
                if ($vi.FileDescription) { $fdesc = $vi.FileDescription.Trim() }
                if ($vi.ProductName) { $pname = $vi.ProductName.Trim() }
            } catch {}
        }
        return [PSCustomObject]@{
            name = $g.name
            pid = $g.pid
            proc_count = $g.proc_count
            ram_mb = $g.ram_mb
            cpu_s = $g.cpu_s
            exe_path = $ep
            file_desc = $fdesc
            product_name = $pname
        }
    }

    $topRam = @($grouped | Sort-Object ram_mb -Descending | Select-Object -First 5 | ForEach-Object { Enrich-App $_ })
    $topCpu = @($grouped | Sort-Object cpu_s -Descending | Select-Object -First 5 | ForEach-Object { Enrich-App $_ })
    return @{
        top_ram = $topRam
        top_cpu = $topCpu
    }
}
