# Bounded, read-only Windows performance sampling. No installation or network.
[CmdletBinding()]
param(
    [ValidateRange(1, 30)][int]$SampleCount = 6,
    [ValidateRange(1, 10)][int]$IntervalSeconds = 2,
    [switch]$IncludeGpu
)

if ($env:OS -ne 'Windows_NT') {
    throw 'This collector requires Windows.'
}

function Get-Metric {
    param(
        [Parameter(Mandatory = $true)][string]$ClassName,
        [Parameter(Mandatory = $true)][string]$Property,
        [string]$Filter = '',
        [uint64]$Maximum = [uint64]::MaxValue,
        [switch]$MaximumInstance
    )

    try {
        $query = @{
            ClassName = $ClassName
            Property = @($Property)
            OperationTimeoutSec = 5
            ErrorAction = 'Stop'
            WarningAction = 'SilentlyContinue'
            Verbose = $false
            Debug = $false
        }
        if ($Filter) { $query.Filter = $Filter }
        $rows = @(Get-CimInstance @query)
        if ($rows.Count -eq 0 -or (-not $MaximumInstance -and $rows.Count -ne 1)) {
            return $null
        }

        $peak = [uint64]0
        foreach ($row in $rows) {
            $value = $row.$Property
            # A missing or malformed reading is not a measured zero.
            if ($null -eq $value -or
                ($value -isnot [uint32] -and $value -isnot [uint64] -and
                 $value -isnot [int32] -and $value -isnot [int64]) -or
                $value -lt 0 -or $value -gt $Maximum) {
                return $null
            }
            if ($value -gt $peak) { $peak = [uint64]$value }
        }
        return $peak
    } catch {
        # Provider errors can contain identifiers and paths. Keep only null.
        return $null
    }
}

$clock = [System.Diagnostics.Stopwatch]::StartNew()
$readings = [System.Collections.Generic.List[object]]::new()
for ($i = 0; $i -lt $SampleCount; $i++) {
    if ($i -gt 0) { Start-Sleep -Seconds $IntervalSeconds }

    $cpu = Get-Metric -ClassName Win32_PerfFormattedData_PerfOS_Processor -Property PercentProcessorTime -Filter "Name = '_Total'" -Maximum 100
    $memory = Get-Metric -ClassName Win32_PerfFormattedData_PerfOS_Memory -Property AvailableBytes
    $disk = Get-Metric -ClassName Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Property DiskBytesPersec -Filter "Name = '_Total'"
    $gpu = $null
    if ($IncludeGpu) {
        # Maximum reported instance only, NOT total GPU utilization.
        # Do not export engine names, process IDs, or adapter identifiers.
        $gpu = Get-Metric -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine -Property UtilizationPercentage -Maximum 100 -MaximumInstance
    }

    $readings.Add([ordered]@{
        elapsed_ms = $clock.ElapsedMilliseconds
        cpu_percent = $cpu
        memory_available_bytes = $memory
        disk_bytes_per_second = $disk
        gpu_max_instance_percent = $gpu
    })
}
$clock.Stop()

[ordered]@{
    schema_version = 1
    requested_samples = $SampleCount
    interval_seconds = $IntervalSeconds
    gpu_requested = [bool]$IncludeGpu
    samples = @($readings.ToArray())
} | ConvertTo-Json -Depth 5
