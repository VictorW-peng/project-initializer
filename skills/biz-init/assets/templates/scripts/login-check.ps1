            if ($Action -in 'check','start' -and $role -eq '@OWNER@') {
                $inputs = @()
                if ($env:XJ_ENTRY_ENABLED -ne 'false') { $inputs += @(@REQUIRED@) }
                if ($env:XJ_FIRST_VISIT -eq 'base_role') { $inputs += 'XJ_BASE_ROLE_KEY' }
                foreach ($key in $inputs) {
                    if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($key))) {
                        Write-Output "[WARN] $role configure $key in process environment"
                    }
                }
                Write-Output "[WARN] $role verify administrator access and XJ_LOCAL_MEMBER_IDS before deployment"
            }
