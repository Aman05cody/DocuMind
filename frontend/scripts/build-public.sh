#!/usr/bin/env bash
# Static export uses the same frontend components; API is served by FastAPI on the same origin.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -e next.config.mjs || -e .api-for-ssr ]]; then echo "Unexpected temporary build state"; exit 1; fi
mv app/api .api-for-ssr
trap 'mv .api-for-ssr app/api; rm -f next.config.mjs' EXIT
printf 'export default { output: "export", images: { unoptimized: true } };\n' > next.config.mjs
NEXT_TELEMETRY_DISABLED=1 npm run build
test -f out/index.html
