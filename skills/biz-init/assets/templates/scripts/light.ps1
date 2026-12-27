                    if ($role -eq 'agent') {
                        if ([string]::IsNullOrWhiteSpace($env:AGENT_ID)) { throw 'Missing AGENT_ID.' }
                        if ($env:AGENT_BRIDGE_ENABLED -and $env:AGENT_BRIDGE_ENABLED -ne 'false') {
                            throw 'AGENT_BRIDGE_ENABLED conflicts with light mode.'
                        }
@SETTINGS@
                    } elseif ($role -eq 'frontend') {
                        $overrides.POSTGRESQL_DATABASE_URL = $null
                        $overrides.OPENAI_API_KEY = $null
                    }
                    $overrides.AGENT_BRIDGE_TOKEN = $null
