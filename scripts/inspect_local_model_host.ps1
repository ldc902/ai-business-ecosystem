[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

function Convert-BytesToGiB {
    param([AllowNull()][object]$Value)

    if ($null -eq $Value) {
        return $null
    }

    try {
        $bytes = [double]$Value
        if ($bytes -lt 0) {
            return $null
        }
        return [math]::Round($bytes / 1GB, 2)
    }
    catch {
        return $null
    }
}

try {
    $computer = Get-CimInstance -ClassName Win32_ComputerSystem
    $operatingSystem = Get-CimInstance -ClassName Win32_OperatingSystem
    $processors = @(
        Get-CimInstance -ClassName Win32_Processor |
            ForEach-Object {
                [ordered]@{
                    name = [string]$_.Name
                    cores = [int]$_.NumberOfCores
                    logical_processors = [int]$_.NumberOfLogicalProcessors
                }
            }
    )

    $graphics = @(
        Get-CimInstance -ClassName Win32_VideoController |
            ForEach-Object {
                [ordered]@{
                    name = [string]$_.Name
                    driver_version = [string]$_.DriverVersion
                    # WMI's AdapterRAM field can be capped/truncated on some GPUs.
                    # Treat this value as diagnostic only, not authoritative VRAM.
                    wmi_reported_adapter_ram_gib = Convert-BytesToGiB $_.AdapterRAM
                }
            }
    )

    $fixedDisks = @(
        Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DriveType=3" |
            ForEach-Object {
                [ordered]@{
                    drive = [string]$_.DeviceID
                    size_gib = Convert-BytesToGiB $_.Size
                    free_gib = Convert-BytesToGiB $_.FreeSpace
                }
            }
    )

    $ollamaCommand = Get-Command -Name "ollama" -ErrorAction SilentlyContinue

    $report = [ordered]@{
        report = "local_model_host_hardware_inventory"
        captured_at_utc = [DateTime]::UtcNow.ToString("o")
        powershell_version = $PSVersionTable.PSVersion.ToString()
        operating_system = [ordered]@{
            name = [string]$operatingSystem.Caption
            version = [string]$operatingSystem.Version
            build = [string]$operatingSystem.BuildNumber
            architecture = [string]$operatingSystem.OSArchitecture
        }
        memory = [ordered]@{
            total_ram_gib = Convert-BytesToGiB $computer.TotalPhysicalMemory
        }
        processors = $processors
        graphics_adapters = $graphics
        fixed_disks = $fixedDisks
        ollama_cli_detected = [bool]($null -ne $ollamaCommand)
        network_access_used = $false
        secrets_or_environment_files_read = $false
        files_written = $false
        installations_or_downloads_performed = $false
    }

    $report | ConvertTo-Json -Depth 6
}
catch {
    Write-Error ("Hardware inventory failed: " + $_.Exception.Message)
    exit 1
}
