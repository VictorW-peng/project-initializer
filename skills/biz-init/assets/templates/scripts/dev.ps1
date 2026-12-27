#Requires -Version 5.1
param(
    [Parameter(Mandatory, Position=0)]
    [ValidateSet('start', 'stop', 'status', 'check', 'install')][string]$Action,
    [Parameter(Position=1)]
    [ValidateSet('local', 'test')][string]$Environment = 'local',
    [Parameter()][ValidateNotNullOrEmpty()][string[]]$Services
)
$ErrorActionPreference = 'Stop'
if ($Action -ne 'start' -and $PSBoundParameters.ContainsKey('Environment')) {
    throw 'Only start accepts an environment (local or test).'
}
$projectRoot = Split-Path -Parent $PSScriptRoot
$components = @(@COMPONENTS@)
$selected = $components
if ($PSBoundParameters.ContainsKey('Services')) {
    $names = @()
    foreach ($name in ($Services -split ',')) {
        if ($name -notin $components.Role -or $name -in $names) {
            throw "Unknown, empty or duplicate service. Available: $($components.Role -join ', ')"
        }
        $names += $name
    }
    $selected = @($components | Where-Object { $_.Role -in $names })
}
if ($Action -eq 'stop') { [array]::Reverse($selected) }

function Test-JavaTools {
    # Reuse native read-only Maven/JDK toolchain detection across unified and legacy layouts.
    if (Test-Path -LiteralPath 'scripts/windows/common.ps1' -PathType Leaf) {
        . .\scripts\windows\common.ps1
        . .\scripts\windows\project.ps1
    } else {
        . .\windows\common.ps1
        . .\windows\project.ps1
    }
    if (Get-Command Get-MavenTools -CommandType Function -ErrorAction SilentlyContinue) {
        Get-MavenTools
        Write-Output '[OK] Java and Maven toolchain'
    } else {
        Write-Output '[NOT CHECKED] Run native script to verify Java and Maven.'
    }
}

function Test-LocalSettings($Keys, $Files) {
    # Read assignments as data. Process variables take priority over file defaults.
    $values = @{}
    foreach ($file in $Files) {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { continue }
        foreach ($line in Get-Content -LiteralPath $file -Encoding UTF8) {
            if ($line -match '^\s*(?:export\s+)?(\w+)\s*=(.*)$' -and $Matches[1] -in $Keys) {
                $values[$Matches[1]] = $Matches[2].Trim().Trim('"', "'")
            }
        }
    }
    foreach ($key in $Keys) {
        $value = [Environment]::GetEnvironmentVariable($key)
        if ($null -eq $value) { $value = $values[$key] }
        if ([string]::IsNullOrWhiteSpace($value) -or $value -match '^#|REPLACE_WITH_|replace-me') {
            Write-Output "[WARN] Configure $key in the process environment or local private settings."
        }
    }
}

function Get-UnifiedEntry {
    foreach ($candidate in @('service.ps1', 'dev.ps1')) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    return $null
}

function Test-Component($Item) {
    $role = $Item.Role
    if (@BRIDGE_ENABLED@ -and $role -in @('backend','agent')) {
        foreach ($key in 'AGENT_ID', 'AGENT_BRIDGE_TOKEN') {
            if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($key))) {
                Write-Output "[WARN] $role configure $key in process environment"
            }
        }
    }
    $entry = Get-UnifiedEntry
    [string[]]$files = if ($entry) { $entry } else { 'windows/install.ps1', 'windows/start.ps1', 'windows/stop.ps1' }
    if ($role -eq 'agent') {
        $files += '.env.example'
        Test-LocalSettings @('OPENAI_BASE_URL', 'OPENAI_API_KEY', 'OPENAI_MODEL') '.env.local'
    } else { $files += '.env.local' }
    if ($role -eq 'backend' -and $Item.Template -in @('java-backend', 'python-backend', 'java-react', 'python-react')) {
        if ($Item.Template -in @('java-backend', 'java-react')) {
            Test-LocalSettings @('DATABASE_URL', 'DATABASE_USERNAME', 'DATABASE_PASSWORD', 'TOKEN_SECRET') @('.env.local', '.env.local.local')
        } else { Test-LocalSettings 'DATABASE__URL' @('.env.local', '.env.local.local') }
        Write-Output '[NOT CHECKED] Confirm database and external dependencies before starting.'
    }
    $tools = @()
    $receipt = $null
    if ($role -eq 'frontend') {
        $files += 'package.json', 'package-lock.json', '.npmrc'
        $tools = 'node.exe', 'npm.cmd'
        $receipt = 'node_modules/.windows-dependencies.json'
    } elseif ($Item.Template -like 'java-*') {
        $files += 'pom.xml'
        $tools = @('mvn.cmd')
        if (-not $env:JAVA_HOME) { $tools += 'java.exe', 'javac.exe' }
    } else {
        $files += 'pyproject.toml', 'uv.lock'
        $tools = @('uv.exe')
        $venv = if ($entry -and $Item.Template -eq 'agent') { '.venv' } else { '.venv-windows' }
        if ($Item.Template -eq 'python-service' -and $env:SERVICE_VENV) { $venv = $env:SERVICE_VENV }
        $receipt = Join-Path $venv 'Scripts/python.exe'
        if (-not (Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue)) {
            Write-Output '[WARN] Python not on PATH. Check that uv can locate the required interpreter.'
        }
    }

    $missing = @($files | Where-Object { -not (Test-Path -LiteralPath $_ -PathType Leaf) })
    $missing += @($tools | Where-Object { -not (Get-Command $_ -CommandType Application -ErrorAction SilentlyContinue) })
    if ($missing.Count) { throw "Restore required files or tools: $($missing -join ', ')" }
    Write-Output '[OK] Required files and commands present'
    if ($receipt) {
        $installed = Test-Path -LiteralPath $receipt -PathType Leaf
        if ($Item.Template -eq 'python-service') {
            $mode = Join-Path $venv '.service-mode'
            $installed = $installed -and (Test-Path -LiteralPath $mode -PathType Leaf) -and
                ((Get-Content -LiteralPath $mode -Encoding UTF8 -Raw).Trim() -eq 'http')
        }
        if ($installed) {
            Write-Output '[OK] Local dependency directory detected'
        } else {
            Write-Output "[WARN] Dependencies missing. Run .\scripts\install.ps1 -Services $role"
        }
        Write-Output '[NOT CHECKED] Tool versions and dependency consistency are validated by the native scripts.'
    } else {
        if ((Test-Path -LiteralPath 'scripts/windows/project.ps1') -or (Test-Path -LiteralPath 'windows/check-toolchain.ps1')) {
            try { Test-JavaTools }
            catch { throw 'Java toolchain check failed. Verify JAVA_HOME and Maven 3.9.x installation.' }
        } else { Write-Output '[NOT CHECKED] Java toolchain versions' }
        Write-Output "[NOT CHECKED] Maven dependencies. For first use run .\scripts\install.ps1 -Services $role"
    }
}

function Get-ServiceHealth($Item) {
    $entry = Get-UnifiedEntry
    if ($entry -or (Test-Path -LiteralPath 'windows/status.ps1' -PathType Leaf)) {
        # Bound the optional native probe independently of the HTTP timeout.
        $probe = [PowerShell]::Create()
        try {
            if ($entry) {
                $null = $probe.AddScript('param($dir, $script) Set-Location -LiteralPath $dir; $out = & ".\$script" status; [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out }').AddArgument($PWD.Path).AddArgument($entry)
            } else {
                $null = $probe.AddScript('param($dir) Set-Location -LiteralPath $dir; $out = & .\windows\status.ps1; [pscustomobject]@{ Code = $LASTEXITCODE; Out = $out }').AddArgument($PWD.Path)
            }
            $task = $probe.BeginInvoke()
            if ($task.AsyncWaitHandle.WaitOne(3000)) {
                $res = $probe.EndInvoke($task) | Select-Object -Last 1
                if ($res -and $entry -and $res.Code -eq 3) { return 'Stopped' }
                if ($res -and -not $probe.HadErrors) {
                    if ($res.Out -contains 'Stopped') { return 'Stopped' }
                    # A pure PowerShell status script may leave LASTEXITCODE unset.
                    if ($entry -and ($null -eq $res.Code -or $res.Code -eq 0) -and
                        @($res.Out).Count -eq 1 -and $res.Out -ccontains 'Windows service is stopped.') {
                        return 'Stopped'
                    }
                }
            } else { $probe.Stop() }
        } finally { $probe.Dispose() }
    }
    $request = [Net.WebRequest]::Create("http://127.0.0.1:$($Item.Port)$($Item.Health)")
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 2000
    $response = $null
    try {
        $response = $request.GetResponse()
        if ([int]$response.StatusCode -in (200..299)) { return 'Accessible (HTTP only)' }
        return 'Not ready'
    } catch [Net.WebException] {
        $response = $_.Exception.Response
        if ($response) { return 'Not ready' }
        return 'Unknown'
    } finally {
        if ($response) { $response.Close() }
    }
}

$completed = @()
$failed = @()
foreach ($item in $selected) {
    $role = $item.Role
    $directory = Join-Path $projectRoot $item.Dir
    Write-Output "[$role] $Action"
    $private:loginSaved = @{}
    try {
        if ($role -ne '@LOGIN_OWNER@') {
            foreach ($key in @('AUTH_LOGIN_MODE') + @(Get-ChildItem Env:XJ_* -Name)) {
                if (Test-Path -LiteralPath "Env:$key") {
                    $loginSaved[$key] = [Environment]::GetEnvironmentVariable($key)
                    Remove-Item -LiteralPath "Env:$key"
                }
            }
        }
        Push-Location -LiteralPath $directory
        try {
            $entry = Get-UnifiedEntry
            $global:LASTEXITCODE = 0
@LOGIN_CHECK@
            switch ($Action) {
                'check' { Test-Component $item }
                'status' { Write-Output "$role $($item.Port) $(Get-ServiceHealth $item)" }
                'start' {
                    $overrides = @{}
@BRIDGE@
@LOGIN_START@
                    $saved = @{}
                    try {
                        foreach ($key in $overrides.Keys) {
                            $saved[$key] = [Environment]::GetEnvironmentVariable($key)
                            [Environment]::SetEnvironmentVariable($key, $overrides[$key])
                        }
                        if ($entry) { & ".\$entry" start $Environment } else { & .\windows\start.ps1 -Environment $Environment }
                        if (-not $? -or ($LASTEXITCODE -and $LASTEXITCODE -ne 0)) { throw 'Native start failed.' }
                    } finally {
                        foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key]) }
                    }
                }
                'stop' {
                    if ($entry) { & ".\$entry" stop } else { & .\windows\stop.ps1 }
                    if (-not $? -or ($LASTEXITCODE -and $LASTEXITCODE -ne 0)) { throw 'Native stop failed.' }
                }
                'install' {
                    if ($entry) {
                        if ($item.Template -eq 'python-service') { & ".\$entry" install http } else { & ".\$entry" install }
                    } else {
                        $options = @{}
                        if ($item.Template -eq 'python-service') { $options.Mode = 'http' }
                        & .\windows\install.ps1 @options
                    }
                    if (-not $? -or ($LASTEXITCODE -and $LASTEXITCODE -ne 0)) { throw 'Native install failed.' }
                }
            }
        } finally { Pop-Location }
        $completed += $role
    } catch {
        if ($Action -eq 'status') {
            Write-Output "$role $($item.Port) Unknown"
        } elseif ($Action -eq 'check') {
            Write-Output "[FAIL] $role - $($_.Exception.Message)"
            $failed += $role
        } else {
            $pending = @($selected.Role | Where-Object { $_ -ne $role -and $_ -notin $completed })
            Write-Output "[FAIL] $Action failed: $role"
            Write-Output "Completed: $($completed -join ', ')"
            Write-Output "Remaining: $($pending -join ', ')"
            Write-Output "Fix the cause and retry with -Services $role."
            if ($Action -eq 'start' -and $completed.Count) {
                Write-Output "To stop completed services run .\scripts\dev.ps1 stop -Services $($completed -join ',')"
            }
            throw
        }
    } finally {
        foreach ($key in $loginSaved.Keys) {
            [Environment]::SetEnvironmentVariable($key, $loginSaved[$key])
        }
    }
}
if ($failed.Count) { throw "Check failed: $($failed -join ', ')" }
