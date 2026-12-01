[CmdletBinding()]
param(
    [string]$BaseUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Stop"

# This helper is intentionally restricted to local loopback HTTP.
$baseUri = [Uri]::new($BaseUrl)
$hostName = $baseUri.DnsSafeHost.Replace("[", "").Replace("]", "")
$ipAddress = $null
$isLoopback = $hostName -ieq "localhost"

if ([System.Net.IPAddress]::TryParse($hostName, [ref]$ipAddress)) {
    $isLoopback = [System.Net.IPAddress]::IsLoopback($ipAddress)
}

if (
    $baseUri.Scheme -ne "http" -or
    -not $isLoopback -or
    -not [string]::IsNullOrEmpty($baseUri.UserInfo) -or
    -not [string]::IsNullOrEmpty($baseUri.Query) -or
    -not [string]::IsNullOrEmpty($baseUri.Fragment) -or
    $baseUri.AbsolutePath.TrimEnd("/") -ne ""
) {
    throw "BaseUrl must be a plain local loopback URL, such as http://127.0.0.1:8000."
}

$ownerKey = Read-Host "Enter OWNER_ADMIN_API_KEY (input is hidden)" -AsSecureString
if ($null -eq $ownerKey -or $ownerKey.Length -lt 32) {
    throw "The owner-admin key must contain at least 32 characters."
}

$keyPointer = [IntPtr]::Zero
$plainKey = $null
$headers = $null

try {
    $keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($ownerKey)
    $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer)
    $headers = @{
        Authorization = "Bearer $plainKey"
        Accept = "application/json"
    }

    $paths = @(
        "/v1/owner/providers/openai-canary/preview",
        "/v1/owner/providers/readiness",
        "/v1/owner/provider-spend/rate-cards?limit=1000",
        "/v1/owner/provider-spend/limits",
        "/v1/owner/provider-spend/summary",
        "/v1/owner/provider-spend/reservations/unresolved?limit=1000",
        "/v1/owner/provider-data-sharing/grants?limit=1000"
    )

    $results = [System.Collections.Generic.List[object]]::new()
    foreach ($path in $paths) {
        $uri = $baseUri.GetLeftPart([UriPartial]::Authority) + $path
        try {
            $data = Invoke-RestMethod -Method Get -Uri $uri -Headers $headers -TimeoutSec 20
            $results.Add([pscustomobject]@{
                path = $path
                ok = $true
                data = $data
            }) | Out-Null
        }
        catch {
            $statusCode = $null
            $response = $_.Exception.Response
            if ($null -ne $response -and $null -ne $response.StatusCode) {
                try { $statusCode = [int]$response.StatusCode } catch { }
            }
            $results.Add([pscustomobject]@{
                path = $path
                ok = $false
                http_status = $statusCode
                error_type = $_.Exception.GetType().Name
            }) | Out-Null
        }
    }

    $report = [ordered]@{
        review = "MVP-03D.3 owner-run read-only readiness"
        generated_at_utc = [DateTime]::UtcNow.ToString("o")
        base_url = $baseUri.GetLeftPart([UriPartial]::Authority)
        methods_used = @("GET")
        provider_request_sent_by_helper = $false
        spend_reservation_created_by_helper = $false
        data_sharing_grant_mutated_by_helper = $false
        environment_or_database_modified_by_helper = $false
        results = $results.ToArray()
    }

    $report | ConvertTo-Json -Depth 20
}
finally {
    $headers = $null
    $plainKey = $null
    if ($keyPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer)
    }
    if ($null -ne $ownerKey) {
        $ownerKey.Dispose()
    }
}
