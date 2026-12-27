            if [[ $role == '@OWNER@' ]]; then
                export AUTH_LOGIN_MODE=xinjing
                export XJ_ENTRY_ENABLED="${XJ_ENTRY_ENABLED:-true}" XJ_FIRST_VISIT="${XJ_FIRST_VISIT:-pending}"
            fi
