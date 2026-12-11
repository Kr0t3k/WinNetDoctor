[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ifMetrics = @{}
Get-NetIPInterface -AddressFamily IPv4 -ErrorAction SilentlyContinue | ForEach-Object {
    $ifMetrics[$_.InterfaceIndex] = [int]$_.InterfaceMetric
}
$route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -AddressFamily IPv4 -ErrorAction SilentlyContinue |
         Sort-Object {
             $rm = if ($null -ne $_.RouteMetric) { [int]$_.RouteMetric } else { 9999 }
             $im = if ($ifMetrics.ContainsKey($_.InterfaceIndex)) {
                 $ifMetrics[$_.InterfaceIndex]
             } elseif ($null -ne $_.InterfaceMetric) {
                 [int]$_.InterfaceMetric
             } else {
                 0
             }
             $rm + $im
         } | Select-Object -First 1
if ($route) {
    $idx = $route.InterfaceIndex
    $ad = Get-NetAdapter -InterfaceIndex $idx -ErrorAction SilentlyContinue
    $ip = (Get-NetIPAddress -InterfaceIndex $idx -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress
    $dns = (Get-DnsClientServerAddress -InterfaceIndex $idx -AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses
    [PSCustomObject]@{
        adapter = if ($ad) { $ad.Name } else { "Unknown" }
        link_speed = if ($ad) { [string]$ad.LinkSpeed } else { "N/A" }
        mac_address = if ($ad -and $ad.MacAddress) { [string]$ad.MacAddress } else { "" }
        local_ip = $ip
        gateway = $route.NextHop
        dns_servers = @($dns)
    } | ConvertTo-Json -Compress
}
