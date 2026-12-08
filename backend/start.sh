#!/usr/bin/env bash
set -euo pipefail

units=(pets-api.service pets-worker.service)
journal=(journalctl --user --user-unit=pets-api.service --user-unit=pets-worker.service --no-pager -o short-iso)
case "$#:${1:-}" in
    0:) ;;
    1:--logs) exec "${journal[@]}" -n 80 -f ;;
    *) printf '用法: %s [--logs]\n' "$0" >&2; exit 2 ;;
esac

for unit in "${units[@]}"; do
    if [[ $(systemctl --user show "$unit" --property=LoadState --value) != loaded ]]; then
        printf '找不到服务 %s，请使用部署账号运行并检查服务配置。\n' "$unit" >&2
        exit 1
    fi
    if systemctl --user is-active --quiet "$unit"; then
        printf '%s 正在运行，将重启。\n' "$unit"
    else
        printf '%s 未运行，将启动。\n' "$unit"
    fi
done

if systemctl --user restart "${units[@]}"; then
    deadline=$((SECONDS + 30))
    while (( SECONDS < deadline )); do
        if systemctl --user is-active --quiet pets-api.service &&
            systemctl --user is-active --quiet pets-worker.service &&
            curl --noproxy '*' -fs --max-time 2 http://127.0.0.1:5080/api/health |
                python3 -c 'import json, sys; h = json.load(sys.stdin); sys.exit(h.get("status") != "ok" or h.get("environment") != "dev")' 2>/dev/null; then
            printf 'API 和审核 worker 已启动，dev 健康检查通过。\n'
            printf '实时日志: %s --logs\n' "$0"
            exit 0
        fi
        sleep 1
    done
fi

printf '启动失败或健康检查超时，以下为最近 80 条服务日志。\n' >&2
"${journal[@]}" -n 80 >&2 || true
exit 1
