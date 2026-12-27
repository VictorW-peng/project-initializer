                    if ($role -in @('backend','agent')) {
                        if ([string]::IsNullOrWhiteSpace($env:AGENT_ID)) { throw 'Missing AGENT_ID.' }
                        $overrides.AGENT_BRIDGE_ENABLED = 'true'
                        if ($role -eq 'agent') {
                            $overrides.AGENT_AUTH_MODE = 'required'
                            $overrides.AGENT_ID = $env:AGENT_ID
                            $overrides.AGENT_BRIDGE_BASE_URL = 'http://127.0.0.1:@PORT@'
                            $overrides.AGENT_BRIDGE_COOKIE_NAME = "app_session_@APPLICATION@_$Environment"
                        } else {
                            $overrides.AGENT_BRIDGE_APP_ID = $env:AGENT_ID
                        }
                    } else {
                        $overrides.AGENT_BRIDGE_TOKEN = $null
                    }
