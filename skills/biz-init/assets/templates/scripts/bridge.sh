            if [[ $role == agent || $role == backend ]]; then
                : "${AGENT_ID:?Set AGENT_ID}"
                export AGENT_BRIDGE_ENABLED=true
                if [[ $role == agent ]]; then
                    export AGENT_AUTH_MODE=required AGENT_ID
                    export AGENT_BRIDGE_BASE_URL=http://127.0.0.1:@PORT@
                    export AGENT_BRIDGE_COOKIE_NAME="app_session_@APPLICATION@_$environment"
                else
                    export AGENT_BRIDGE_APP_ID="$AGENT_ID"
                fi
            else
                unset AGENT_BRIDGE_TOKEN
            fi
