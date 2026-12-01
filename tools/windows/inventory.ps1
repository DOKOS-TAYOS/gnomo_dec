# Experimental local read-only inventory. No network, elevation or settings changes.
# Test on supported Windows builds before production use. JSON only on stdout.
[CmdletBinding()]
param()

if ($env:OS -ne 'Windows_NT') {
    throw 'This collector requires Windows.'
}

function Get-SnapshotSection {
    param(
        [Parameter(Mandatory = $true)][string]$ClassName,
        [Parameter(Mandatory = $true)][string[]]$Properties,
        [string]$Filter = ''
    )
    try {
        $query = @{
            ClassName = $ClassName
            Property = $Properties
            ErrorAction = 'Stop'
            OperationTimeoutSec = 10
        }
        if ($Filter) { $query.Filter = $Filter }
        $items = @(Get-CimInstance @query | Select-Object -Property $Properties)
        return [ordered]@{
            status = 'ok'
            items = $items
        }
    } catch {
        # Error details can contain private paths or identifiers. Do not emit them.
        return [ordered]@{
            status = 'unavailable'
            items = @()
            error_type = $_.Exception.GetType().Name
        }
    }
}

$result = [ordered]@{
    schema_version = 1
    collected_at_utc = [DateTime]::UtcNow.ToString('o')
    os = Get-SnapshotSection -ClassName Win32_OperatingSystem -Properties @('Caption','Version','BuildNumber','OSArchitecture')
    system = Get-SnapshotSection -ClassName Win32_ComputerSystem -Properties @('Manufacturer','Model','TotalPhysicalMemory')
    cpu = Get-SnapshotSection -ClassName Win32_Processor -Properties @('Name','NumberOfCores','NumberOfLogicalProcessors')
    gpu = Get-SnapshotSection -ClassName Win32_VideoController -Properties @('Name','DriverVersion')
    fixed_storage = Get-SnapshotSection -ClassName Win32_LogicalDisk -Properties @('Size','FreeSpace') -Filter 'DriveType = 3'
}
$result | ConvertTo-Json -Depth 6
