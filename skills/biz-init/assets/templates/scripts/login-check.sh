    if [[ ( $action == check || $action == start ) && $role == '@OWNER@' ]]; then
        local key inputs=()
        if [[ ${XJ_ENTRY_ENABLED:-true} != false ]]; then inputs+=(@REQUIRED@); fi
        if [[ ${XJ_FIRST_VISIT:-pending} == base_role ]]; then inputs+=(XJ_BASE_ROLE_KEY); fi
        for key in "${inputs[@]}"; do
            [[ ${!key-} =~ [^[:space:]] ]] || echo "[WARN] $role configure $key in process environment"
        done
        echo "[WARN] $role verify administrator access and XJ_LOCAL_MEMBER_IDS before deployment"
    fi
