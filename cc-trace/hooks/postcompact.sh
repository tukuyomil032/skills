#!/usr/bin/env bash
set -euo pipefail
exec nu "$(cd "$(dirname "$0")" && pwd)/postcompact.nu" "$@"
