                    if ($role -eq '@OWNER@') {
                        $overrides.AUTH_LOGIN_MODE = 'xinjing'
                        if (!$env:XJ_ENTRY_ENABLED) { $overrides.XJ_ENTRY_ENABLED = 'true' }
                        if (!$env:XJ_FIRST_VISIT) { $overrides.XJ_FIRST_VISIT = 'pending' }
                    }
