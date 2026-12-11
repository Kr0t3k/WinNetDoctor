[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
$cs = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
$mb = Get-CimInstance Win32_BaseBoard -ErrorAction SilentlyContinue | Select-Object -First 1
$bios = Get-CimInstance Win32_BIOS -ErrorAction SilentlyContinue | Select-Object -First 1
$enc = Get-CimInstance Win32_SystemEnclosure -ErrorAction SilentlyContinue | Select-Object -First 1
$cpus = @(Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue)
$cpuLoad = ($cpus | Measure-Object -Property LoadPercentage -Average).Average
$cpu0 = if ($cpus.Count -gt 0) { $cpus[0] } else { $null }
$startupItems = @(Get-CimInstance Win32_StartupCommand -ErrorAction SilentlyContinue)
$startup = $startupItems.Count
$startupNames = @($startupItems | ForEach-Object { if ($_.Name) { $_.Name.Trim() } } | Where-Object { $_ } | Select-Object -Unique -First 15)
$totalRam = if ($os) { [math]::Round($os.TotalVisibleMemorySize / 1MB, 2) } else { 0 }
$freeRam = if ($os) { [math]::Round($os.FreePhysicalMemory / 1MB, 2) } else { 0 }
$usedRam = [math]::Round($totalRam - $freeRam, 2)
$uptime = if ($os) { [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1) } else { 0 }

# Extended OS build and version fields from the registry
$ntCur = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
$dispVer = if ($ntCur -and $ntCur.DisplayVersion) { [string]$ntCur.DisplayVersion } elseif ($ntCur -and $ntCur.ReleaseId) { [string]$ntCur.ReleaseId } else { "" }
$ubr = if ($ntCur -and $null -ne $ntCur.UBR) { [string]$ntCur.UBR } else { "" }
$osBuild = if ($os -and $os.BuildNumber) { if ($ubr) { "$($os.BuildNumber).$ubr" } else { [string]$os.BuildNumber } } else { "" }
$osInstall = ""
if ($os -and $os.InstallDate) { try { $osInstall = $os.InstallDate.ToString("yyyy-MM-dd") } catch {} }
$osBoot = ""
if ($os -and $os.LastBootUpTime) { try { $osBoot = $os.LastBootUpTime.ToString("yyyy-MM-dd HH:mm") } catch {} }

# UEFI and Secure Boot state (read from registry without Admin, fallback to Confirm-SecureBootUEFI)
$fwType = if ($env:firmware_type) { [string]$env:firmware_type } else { "Unknown" }
$secBoot = "Not Available"
$sbReg = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State' -Name 'UEFISecureBootEnabled' -ErrorAction SilentlyContinue
if ($sbReg -and $null -ne $sbReg.UEFISecureBootEnabled) {
    $secBoot = if ([int]$sbReg.UEFISecureBootEnabled -eq 1) { "Enabled" } else { "Disabled" }
    if ($fwType -eq "Unknown") { $fwType = "UEFI" }
} else {
    try {
        $sbVal = Confirm-SecureBootUEFI -ErrorAction Stop
        $secBoot = if ($sbVal) { "Enabled" } else { "Disabled" }
        if ($fwType -eq "Unknown") { $fwType = "UEFI" }
    } catch {
        if ($fwType -eq "Legacy") { $secBoot = "Unsupported (Legacy BIOS)" }
    }
}

# Active Windows power scheme
$powerPlan = "Unknown / Standard"
try {
    $pcfg = (powercfg /getactivescheme 2>$null) -join " "
    if ($pcfg -match '\(([^)]+)\)') { $powerPlan = $Matches[1].Trim() }
} catch {}

# 64-bit VRAM size from CurrentControlSet avoids the 32-bit (4 GB) cap on Win32_VideoController.AdapterRAM
$regVram = @{}
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue | ForEach-Object {
    $d = $_.DriverDesc
    $qw = $_.'HardwareInformation.qwMemorySize'
    $vBytes = [uint64]0
    if ($qw -is [byte[]] -and $qw.Length -ge 8) {
        $vBytes = [BitConverter]::ToUInt64($qw, 0)
    } elseif ($qw -is [uint64] -or $qw -is [long] -or $qw -is [int]) {
        if ($qw -gt 0) { $vBytes = [uint64]$qw }
    }
    if ($d -and $vBytes -gt 0) { $regVram[$d.Trim()] = $vBytes }
}
$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object {
    $gName = if ($_.Name) { $_.Name.Trim() } else { "Display Adapter" }
    $vramBytes = if ($regVram.ContainsKey($gName)) { $regVram[$gName] } else { [uint64]$_.AdapterRAM }
    $vramGb = if ($vramBytes -gt 0) { [math]::Round($vramBytes / 1GB, 1) } else { 0 }
    $res = if ($_.CurrentHorizontalResolution -and $_.CurrentVerticalResolution) {
        "$($_.CurrentHorizontalResolution)x$($_.CurrentVerticalResolution)"
    } else { "" }
    $drvDate = ""
    if ($_.DriverDate) { try { $drvDate = $_.DriverDate.ToString("yyyy-MM-dd") } catch {} }
    [PSCustomObject]@{
        name = $gName
        vendor = if ($_.AdapterCompatibility) { $_.AdapterCompatibility.Trim() } else { "Unknown" }
        vram_gb = $vramGb
        driver_version = if ($_.DriverVersion) { $_.DriverVersion.Trim() } else { "N/A" }
        driver_date = $drvDate
        resolution = $res
        refresh_hz = if ($_.CurrentRefreshRate) { [int]$_.CurrentRefreshRate } else { 0 }
        bits_per_pixel = if ($_.CurrentBitsPerPixel) { [int]$_.CurrentBitsPerPixel } else { 0 }
        dac_type = if ($_.AdapterDACType) { $_.AdapterDACType.Trim() } else { "N/A" }
        video_mode = if ($_.VideoModeDescription) { $_.VideoModeDescription.Trim() } else { "" }
        pnp_id = if ($_.PNPDeviceID) { $_.PNPDeviceID.Trim() } else { "" }
        status = if ($_.Status) { [string]$_.Status } else { "OK" }
        processor = if ($_.VideoProcessor) { $_.VideoProcessor.Trim() } else { "" }
    }
})

# Physical memory modules and array capacity
$ramArr = Get-CimInstance Win32_PhysicalMemoryArray -ErrorAction SilentlyContinue | Select-Object -First 1
$ramMods = @(Get-CimInstance Win32_PhysicalMemory -ErrorAction SilentlyContinue | ForEach-Object {
    [PSCustomObject]@{
        bank_label = if ($_.BankLabel) { $_.BankLabel.Trim() } else { "" }
        device_locator = if ($_.DeviceLocator) { $_.DeviceLocator.Trim() } else { "" }
        manufacturer = if ($_.Manufacturer) { $_.Manufacturer.Trim() } else { "Unknown" }
        part_number = if ($_.PartNumber) { $_.PartNumber.Trim() } else { "N/A" }
        serial = if ($_.SerialNumber) { $_.SerialNumber.Trim() } else { "" }
        capacity_gb = if ($_.Capacity) { [math]::Round($_.Capacity / 1GB, 1) } else { 0 }
        speed_mhz = if ($_.Speed) { [int]$_.Speed } else { 0 }
        configured_speed_mhz = if ($_.ConfiguredClockSpeed) { [int]$_.ConfiguredClockSpeed } else { 0 }
        form_factor = if ($_.FormFactor) { [int]$_.FormFactor } else { 0 }
        smbios_type = if ($_.SMBIOSMemoryType) { [int]$_.SMBIOSMemoryType } else { 0 }
        voltage_mv = if ($_.ConfiguredVoltage) { [int]$_.ConfiguredVoltage } else { 0 }
        data_width = if ($_.DataWidth) { [int]$_.DataWidth } else { 0 }
        total_width = if ($_.TotalWidth) { [int]$_.TotalWidth } else { 0 }
    }
})

# Physical disks combined with Win32_DiskDrive and optional reliability counters
$ddList = @(Get-CimInstance Win32_DiskDrive -ErrorAction SilentlyContinue)
$pdisks = @(Get-PhysicalDisk -ErrorAction SilentlyContinue | ForEach-Object {
    $fname = if ($_.FriendlyName) { $_.FriendlyName.Trim() } else { "Physical Disk" }
    $matchDd = $ddList | Where-Object { $_.Model -and $fname -and ($_.Model.Trim() -eq $fname -or $_.Model -like "*$fname*") } | Select-Object -First 1
    $relObj = $null
    try {
        $rc = $_ | Get-StorageReliabilityCounter -ErrorAction Stop
        if ($rc) {
            $relObj = [PSCustomObject]@{
                temperature_c = $rc.Temperature
                wear_pct = $rc.Wear
                read_errors_uncorrected = $rc.ReadErrorsUncorrected
                write_errors_uncorrected = $rc.WriteErrorsUncorrected
                power_on_hours = $rc.PowerOnHours
            }
        }
    } catch {}
    [PSCustomObject]@{
        device_id = if ($null -ne $_.DeviceId) { [string]$_.DeviceId } else { "" }
        name = $fname
        media = [string]$_.MediaType
        bus_type = [string]$_.BusType
        health = [string]$_.HealthStatus
        operational_status = [string]$_.OperationalStatus
        firmware = if ($_.FirmwareVersion) { $_.FirmwareVersion.Trim() } else { "N/A" }
        size_gb = [math]::Round($_.Size / 1GB, 0)
        spindle_rpm = if ($_.SpindleSpeed) { [int]$_.SpindleSpeed } else { 0 }
        serial = if ($_.SerialNumber) { $_.SerialNumber.Trim() } else { "" }
        wmi_status = if ($matchDd -and $matchDd.Status) { [string]$matchDd.Status } else { "" }
        partitions = if ($matchDd -and $null -ne $matchDd.Partitions) { [int]$matchDd.Partitions } else { 0 }
        reliability = $relObj
    }
})

$bat = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
$batInfo = if ($bat) {
    $wear = $null
    $desCap = $null
    $fullCap = $null
    try {
        $static = Get-CimInstance -Namespace root\wmi -ClassName BatteryStaticData -ErrorAction Stop | Select-Object -First 1
        $full = Get-CimInstance -Namespace root\wmi -ClassName BatteryFullChargedCapacity -ErrorAction Stop | Select-Object -First 1
        if ($static.DesignedCapacity -gt 0 -and $full.FullChargedCapacity -gt 0) {
            $desCap = [int]$static.DesignedCapacity
            $fullCap = [int]$full.FullChargedCapacity
            $healthPct = [math]::Min(100, [math]::Round(($full.FullChargedCapacity / $static.DesignedCapacity) * 100, 1))
            $wear = [math]::Round(100 - $healthPct, 1)
        }
    } catch {}
    $batStatus = if ($bat.BatteryStatus -in @(2, 6, 7, 8, 9)) {
        "Plugged In / Charging"
    } elseif ($bat.BatteryStatus -eq 3) {
        "Fully Charged (AC)"
    } else {
        "On Battery"
    }
    [PSCustomObject]@{
        present = $true
        name = if ($bat.Name) { $bat.Name.Trim() } else { "Internal Battery" }
        charge_pct = $bat.EstimatedChargeRemaining
        wear_pct = $wear
        design_mwh = $desCap
        full_charge_mwh = $fullCap
        design_voltage_mv = if ($bat.DesignVoltage) { [int]$bat.DesignVoltage } else { 0 }
        est_runtime_min = if ($bat.EstimatedRunTime -and $bat.EstimatedRunTime -lt 100000) { [int]$bat.EstimatedRunTime } else { $null }
        power_plan = $powerPlan
        status = $batStatus
    }
} else {
    [PSCustomObject]@{
        present = $false
        power_plan = $powerPlan
        status = "Desktop / AC Power (No Battery)"
    }
}

$biosDate = ""
if ($bios -and $bios.ReleaseDate) {
    try { $biosDate = $bios.ReleaseDate.ToString("yyyy-MM-dd") } catch {}
}
$chassisCode = if ($enc -and $enc.ChassisTypes -and $enc.ChassisTypes.Count -gt 0) { [int]$enc.ChassisTypes[0] } else { 0 }

[PSCustomObject]@{
    os_caption = if ($os) { $os.Caption.Trim() } else { "" }
    os_details = [PSCustomObject]@{
        display_version = $dispVer
        build = $osBuild
        version = if ($os -and $os.Version) { $os.Version.Trim() } else { "" }
        install_date = $osInstall
        last_boot = $osBoot
        system_dir = if ($os -and $os.WindowsDirectory) { $os.WindowsDirectory.Trim() } else { "C:\Windows" }
        os_arch = if ($os -and $os.OSArchitecture) { $os.OSArchitecture.Trim() } else { "64-bit" }
        startup_names = $startupNames
    }
    computer_model = if ($cs) { ("$($cs.Manufacturer) $($cs.Model)").Trim() } else { "" }
    chassis_code = $chassisCode
    motherboard = [PSCustomObject]@{
        manufacturer = if ($mb -and $mb.Manufacturer) { $mb.Manufacturer.Trim() } else { "Unknown" }
        product = if ($mb -and $mb.Product) { $mb.Product.Trim() } else { "Unknown" }
        version = if ($mb -and $mb.Version) { $mb.Version.Trim() } else { "" }
        serial = if ($mb -and $mb.SerialNumber) { $mb.SerialNumber.Trim() } else { "" }
    }
    bios = [PSCustomObject]@{
        manufacturer = if ($bios -and $bios.Manufacturer) { $bios.Manufacturer.Trim() } else { "" }
        version = if ($bios -and $bios.SMBIOSBIOSVersion) { $bios.SMBIOSBIOSVersion.Trim() } else { "Unknown" }
        release_date = $biosDate
        firmware_type = $fwType
        secure_boot = $secBoot
    }
    cpu_name = if ($cpu0 -and $cpu0.Name) { $cpu0.Name.Trim() } else { "Unknown CPU" }
    cpu_manufacturer = if ($cpu0 -and $cpu0.Manufacturer) { $cpu0.Manufacturer.Trim() } else { "Unknown" }
    cpu_caption = if ($cpu0 -and $cpu0.Caption) { $cpu0.Caption.Trim() } else { "" }
    cpu_current_clock_mhz = if ($cpu0) { [int]$cpu0.CurrentClockSpeed } else { 0 }
    cpu_virtualization = if ($cpu0 -and $null -ne $cpu0.VirtualizationFirmwareEnabled) { [bool]$cpu0.VirtualizationFirmwareEnabled } else { $null }
    cpu_address_width = if ($cpu0) { [int]$cpu0.AddressWidth } else { 64 }
    cpu_physical_cores = if ($cpu0) { [int]$cpu0.NumberOfCores } else { 0 }
    cpu_logical_processors = if ($cpu0) { [int]$cpu0.NumberOfLogicalProcessors } else { 0 }
    cpu_max_clock_mhz = if ($cpu0) { [int]$cpu0.MaxClockSpeed } else { 0 }
    cpu_l2_kb = if ($cpu0) { [int]$cpu0.L2CacheSize } else { 0 }
    cpu_l3_kb = if ($cpu0) { [int]$cpu0.L3CacheSize } else { 0 }
    cpu_socket = if ($cpu0 -and $cpu0.SocketDesignation) { $cpu0.SocketDesignation.Trim() } else { "" }
    cpu_load = [math]::Round([double]$cpuLoad, 1)
    gpus = $gpus
    ram_total_gb = $totalRam
    ram_used_gb = $usedRam
    ram_used_pct = if ($totalRam -gt 0) { [math]::Round(($usedRam / $totalRam) * 100, 1) } else { 0 }
    ram_slots_total = if ($ramArr -and $ramArr.MemoryDevices) { [int]$ramArr.MemoryDevices } else { $ramMods.Count }
    ram_max_gb = if ($ramArr -and $ramArr.MaxCapacity) { [math]::Round($ramArr.MaxCapacity / 1MB, 0) } else { 0 }
    ram_modules = $ramMods
    uptime_hours = $uptime
    startup_count = $startup
    physical_disks = $pdisks
    battery = $batInfo
} | ConvertTo-Json -Depth 5 -Compress
