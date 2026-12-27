#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
declare -a roles=() selected=()
declare -A dirs templates ports paths
register() {
    roles+=("$1")
    dirs[$1]=$2 templates[$1]=$3 ports[$1]=$4 paths[$1]=$5
}
@COMPONENTS@

usage() {
    echo "Usage: bash scripts/dev.sh start [local|test] | stop | status | check | install [--services role,...]" >&2
    echo "Available services: ${roles[*]}" >&2
    exit 2
}

action=${1-}
environment=local
case "$action" in start|stop|status|check|install) shift ;; *) usage ;; esac
if [[ $action == start && ${1-} =~ ^(local|test)$ ]]; then environment=$1; shift; fi
if (( $# )); then
    [[ $# == 2 && $1 == --services && ${2-} =~ ^[a-z]+(,[a-z]+)*$ ]] || usage
    IFS=, read -ra requested <<< "$2"
    for role in "${requested[@]}"; do
        [[ -n ${dirs[$role]-} && " ${selected[*]} " != *" $role "* ]] || usage
        selected+=("$role")
    done
else
    selected=("${roles[@]}")
fi
order=()
for role in "${roles[@]}"; do
    [[ " ${selected[*]} " == *" $role "* ]] || continue
    if [[ $action == stop ]]; then order=("$role" "${order[@]}"); else order+=("$role"); fi
done

# Inspect only known keys. Never source an environment file or display its contents.
configured() {
    local key=$1 value=${!1-} file
    if [[ ! -v $key ]]; then
        for file in "${@:2}"; do
            [[ -f $file ]] || continue
            value=$(grep -m1 "^$key=" "$file" || :)
            [[ -z $value ]] || { value=${value#*=}; break; }
        done
    fi
    value=${value//[\"\'[:space:]]/}
    [[ -n $value && $value != '#'* && $value != *REPLACE_WITH_* && $value != *replace-me* ]]
}

unified_entry() {
    if [[ -f service.sh ]]; then echo service.sh
    elif [[ -f dev.sh ]]; then echo dev.sh; fi
}

check_service() {
    local kind=${templates[$role]} tool file key receipt rc=0 entry
    local files=(install.sh start.sh stop.sh) tools=(setsid)
    if @BRIDGE_ENABLED@ && [[ $role == backend || $role == agent ]]; then
        for key in AGENT_ID AGENT_BRIDGE_TOKEN; do
            [[ ${!key-} =~ [^[:space:]] ]] || echo "[WARN] $role configure $key in process environment"
        done
    fi
    entry=$(unified_entry)
    if [[ -n $entry ]]; then files=("$entry"); fi
    if [[ $role == agent ]]; then files+=(.env.example); else files+=(.env.local); fi
    if [[ $role == frontend ]]; then
        files+=(package.json package-lock.json .npmrc)
        tools+=(node npm)
        if [[ $kind == react-frontend ]]; then
            receipt=node_modules/.linux-dependencies
        else
            receipt=node_modules/.frontend-lock.sha256
        fi
    elif [[ $kind == java-* ]]; then
        files+=(pom.xml)
        tools+=(java javac mvn)
        if [[ $kind == java-backend || $kind == java-react ]]; then
            if [[ -z $entry ]]; then files+=(check-toolchain.sh); fi
            receipt=.runtime/maven-inputs
            if [[ ! -e $receipt && -e .runtime/pom.sha256 ]]; then receipt=.runtime/pom.sha256; fi
            if [[ ! -e $receipt && -d app-server/target ]]; then receipt=app-server/target; fi
            for key in DATABASE_URL DATABASE_USERNAME DATABASE_PASSWORD TOKEN_SECRET; do
                configured "$key" .env.local.local .env.local || echo "[WARN] $role configure $key for local"
            done
        else
            receipt=target/classes
        fi
    else
        files+=(pyproject.toml uv.lock)
        if [[ ($kind == python-backend || $kind == python-react) && -n ${UV_BIN-} ]]; then
            command -v "$UV_BIN" >/dev/null || { echo "[FAIL] $role check UV_BIN"; rc=1; }
        else
            tools+=(uv)
        fi
        if ! command -v python3 >/dev/null; then echo "[WARN] $role confirm uv can locate the required interpreter"; fi
        receipt=.venv/bin/python
        case "$kind" in
            agent)
                for key in OPENAI_BASE_URL OPENAI_MODEL OPENAI_API_KEY; do
                    configured "$key" .env.local || echo "[WARN] $role configure $key in private .env.local or process environment"
                done ;;
            python-backend|python-react)
                configured DATABASE__URL .env.local.local .env.local || echo "[WARN] $role configure DATABASE__URL for local" ;;
            python-service) receipt=${SERVICE_VENV:-.venv}/.service-mode ;;
        esac
    fi
    case "$kind" in agent|*-service|*-backend|react-frontend) tools+=(flock curl) ;; esac
    for file in "${files[@]}"; do
        if [[ ! -f $file ]]; then echo "[FAIL] $role restore $file"; rc=1; fi
    done
    for tool in "${tools[@]}"; do
        if ! command -v "$tool" >/dev/null; then echo "[FAIL] $role install $tool or check PATH"; rc=1; fi
    done
    if [[ -f check-toolchain.sh ]]; then
        if ! bash ./check-toolchain.sh >/dev/null 2>&1; then
            echo "[FAIL] $role inspect toolchain with bash ./check-toolchain.sh"
            rc=1
        else echo "[OK] $role native toolchain check"; fi
    else
        echo "[NOT CHECKED] $role tool versions (no native check)"
    fi
    if [[ ! -e $receipt ]] || [[ $kind == python-service && $(<"$receipt") != http ]]; then
        echo "[WARN] $role dependencies missing; run bash scripts/install.sh --services $role"
    else
        echo "[OK] $role dependency files present; native scripts verify consistency"
    fi
    if [[ $role == backend && ($kind == *-backend || $kind == *-react) ]]; then echo "[NOT CHECKED] $role database and external connectivity"; fi
    if (( rc == 0 )); then echo "[OK] $role required files and commands found"; fi
    return "$rc"
}

status_service() {
    local port=${ports[$role]} native code rc=0 state=Unknown entry
    entry=$(unified_entry)
    if [[ -n $entry ]]; then
        native=$(timeout 3 bash "./$entry" status 2>/dev/null) || rc=$?
        if [[ $rc -eq 3 || $native == Stopped || ( $rc -eq 0 && $native == 'Service is stopped.' ) ]]; then
            state=Stopped
        elif code=$(curl -q --noproxy '*' --max-time 2 -s -o /dev/null -w '%{http_code}' \
            "http://127.0.0.1:$port${paths[$role]}" 2>/dev/null); then
            if [[ $code == 2?? ]]; then state='Accessible (HTTP only)'; else state='Not ready'; fi
        fi
    elif [[ -f status.sh ]] && native=$(timeout 3 bash ./status.sh 2>/dev/null) && [[ $native == Stopped ]]; then
        state=Stopped
    elif code=$(curl -q --noproxy '*' --max-time 2 -s -o /dev/null -w '%{http_code}' \
        "http://127.0.0.1:$port${paths[$role]}" 2>/dev/null); then
        if [[ $code == 2?? ]]; then state='Accessible (HTTP only)'; else state='Not ready'; fi
    fi
    printf '%s %s %s\n' "$role" "$port" "$state"
}

run_service() (
    local entry
    if [[ $role != '@LOGIN_OWNER@' ]]; then
        unset AUTH_LOGIN_MODE "${!XJ_@}"
    fi
    cd "$root/${dirs[$role]}" || return 1
    entry=$(unified_entry)
@LOGIN_CHECK@
    case "$action" in
        check) check_service ;;
        status) status_service ;;
        start)
@BRIDGE@
@LOGIN_START@
            if [[ -n $entry ]]; then bash "./$entry" start "$environment"
            else bash ./start.sh "$environment"; fi ;;
        stop)
            if [[ -n $entry ]]; then bash "./$entry" stop
            else bash ./stop.sh; fi ;;
        install)
            if [[ -n $entry ]]; then
                if [[ ${templates[$role]} == python-service ]]; then bash "./$entry" install http
                else bash "./$entry" install; fi
            elif [[ ${templates[$role]} == python-service ]]; then bash ./install.sh http
            else bash ./install.sh; fi ;;
    esac
)

result=0
for i in "${!order[@]}"; do
    role=${order[i]}
    echo "[$role] $action"
    if ! run_service; then
        if [[ $action == status ]]; then echo "$role ${ports[$role]} Unknown"; continue; fi
        result=1
        [[ $action == check ]] && continue
        echo "[FAIL] $action failed: $role" >&2
        echo "Completed: ${order[*]:0:i}" >&2
        echo "Remaining: ${order[*]:i+1}" >&2
        echo "Fix the failure and retry with --services $role" >&2
        if [[ $action == start && $i -gt 0 ]]; then
            (IFS=,; echo "To stop completed services run bash scripts/dev.sh stop --services ${order[*]:0:i}") >&2
        fi
        break
    fi
done
exit "$result"
