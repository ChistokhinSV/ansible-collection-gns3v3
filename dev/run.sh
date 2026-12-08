#!/usr/bin/env bash
# Runs a command of the dev image (see dev/entrypoint.sh) on this checkout:
#   dev/run.sh sanity|units|integration|changelog|build|shell [args]
#
# Optional environment:
#   GNS3V3_SRC     gns3v3 source tree to test against instead of the released library
#   GNS3_ENV_FILE  env file with GNS3_HOST, GNS3_PORT, GNS3_USER, GNS3_PASSWORD for
#                  integration tests and shell (default: ~/.gns3-mcp/.env)
set -euo pipefail

cd "$(dirname "$0")/.."
src=$(pwd -W 2>/dev/null || pwd)   # pwd -W: Windows path under Git Bash
image=gns3v3-collection-dev
export MSYS_NO_PATHCONV=1          # keep /src etc. as they are under Git Bash

env_file=${GNS3_ENV_FILE:-$HOME/.gns3-mcp/.env}
if command -v cygpath >/dev/null 2>&1; then
    env_file=$(cygpath -w "$env_file")   # docker.exe needs a Windows path
fi

args=(--rm -v "$src:/src:ro" -v gns3v3-collection-pip:/root/.cache/pip)
if [ -n "${GNS3V3_SRC:-}" ]; then
    args+=(-v "$GNS3V3_SRC:/gns3v3:ro")
fi
case "${1:-}" in
    integration)
        args+=(--env-file "$env_file")
        ;;
    shell)
        args+=(-it --env-file "$env_file")
        ;;
    changelog|build)
        args=(--rm -v "$src:/src")   # these write into the checkout
        ;;
esac

docker build -q -t "$image" dev >/dev/null
exec docker run "${args[@]}" "$image" "$@"
