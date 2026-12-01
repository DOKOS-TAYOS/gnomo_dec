# Read a deliberately limited subset of startup registrations, never their commands.
[CmdletBinding()]
param([switch]$IncludeNames)

if ($env:OS -ne 'Windows_NT') { throw 'Windows is required.' }

function Read-RunKey {
    param(
        [Microsoft.Win32.RegistryHive]$Hive,
        [Microsoft.Win32.RegistryView]$View,
        [string]$Scope
    )
    $base = $null
    $key = $null
    $result = [ordered]@{
        scope = $Scope
        state = 'unavailable'
        count = $null
        names = @()
        omitted_names = $null
    }
    try {
        $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($Hive, $View)
        $key = $base.OpenSubKey('Software\Microsoft\Windows\CurrentVersion\Run', $false)
        if ($null -eq $key) {
            $result.state = 'absent'
            $result.count = 0
            return $result
        }
        $count = $key.ValueCount
        if ($count -lt 0) { return $result }
        $result.state = 'observed'
        $result.count = $count
        if ($IncludeNames) {
            if ($count -gt 128) {
                $result.state = 'names_limited'
                $result.omitted_names = $count
                return $result
            }
            $rawNames = @($key.GetValueNames())
            if ($rawNames.Count -ne $count -or $key.ValueCount -ne $count) {
                $result.state = 'changed_during_read'
                $result.count = $null
                return $result
            }
            # Omit empty, excessively long or control/format/surrogate characters.
            # Remaining strings are still untrusted and may contain private data.
            $result.names = @($rawNames | Where-Object {
                $_.Length -gt 0 -and $_.Length -le 128 -and $_ -notmatch '[\p{C}\p{Zl}\p{Zp}]'
            } | Sort-Object)
            $result.omitted_names = $count - $result.names.Count
        }
        return $result
    } catch {
        # Do not expose paths, identity or provider error messages.
        $result.state = 'unavailable'
        $result.count = $null
        $result.names = @()
        $result.omitted_names = $null
        return $result
    } finally {
        if ($null -ne $key) { $key.Dispose() }
        if ($null -ne $base) { $base.Dispose() }
    }
}

$sections = @(
    Read-RunKey -Hive CurrentUser -View Default -Scope 'current_user'
    if ([Environment]::Is64BitOperatingSystem) {
        Read-RunKey -Hive LocalMachine -View Registry64 -Scope 'machine_64'
        Read-RunKey -Hive LocalMachine -View Registry32 -Scope 'machine_32'
    } else {
        Read-RunKey -Hive LocalMachine -View Default -Scope 'machine_default'
    }
)

[ordered]@{
    schema_version = 1
    coverage = 'run_registry_values_only'
    names_requested = [bool]$IncludeNames
    sections = $sections
} | ConvertTo-Json -Depth 5
