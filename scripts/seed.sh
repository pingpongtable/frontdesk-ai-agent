#!/usr/bin/env sh
# Same as `make seed`, for systems without make.
set -e
cd "$(dirname "$0")/../apps/api"
exec uv run pytest -m seed -rs "$@"
