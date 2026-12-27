            if [[ $role == agent ]]; then
                [[ ${AGENT_ID-} =~ [^[:space:]] ]] || { echo 'Missing AGENT_ID.' >&2; return 1; }
                [[ ${AGENT_BRIDGE_ENABLED:-false} == false ]] || { echo 'AGENT_BRIDGE_ENABLED conflicts with light mode.' >&2; return 1; }
@SETTINGS@
            elif [[ $role == frontend ]]; then
                unset POSTGRESQL_DATABASE_URL OPENAI_API_KEY
            fi
            unset AGENT_BRIDGE_TOKEN
