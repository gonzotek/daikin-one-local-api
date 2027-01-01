#!/usr/bin/env bash
# Cut a local YYYY.M.N (CalVer) release for Daikin One Local API.
# Updates manifest.json version, creates a local commit + annotated tag,
# and prints push/release commands for the human to run (never pushes).
set -euo pipefail

MANIFEST_PATH="custom_components/daikin_one_local_api/manifest.json"
DRY_RUN=false
EXPLICIT_VERSION=""

usage() {
  cat <<'EOF'
Usage: scripts/release.sh [--dry-run] [YYYY.M.N]

Cuts a local CalVer release (year.month.releaseInteger, e.g. 2026.12.1, 2027.1.1):
  - Auto-computes the next YYYY.M.N for the current year/month from existing git tags
    unless an explicit YYYY.M.N version is provided.
  - Updates custom_components/daikin_one_local_api/manifest.json "version".
  - Creates a local git commit and annotated git tag matching the version.
  - NEVER pushes to remote; prints exact push/release commands for you to run.

Options:
  --dry-run   Preview the target version and actions without modifying files or git.
  -h, --help  Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "Error: Unknown option '$1'" >&2
      usage >&2
      exit 1
      ;;
    *)
      if [[ -n "$EXPLICIT_VERSION" ]]; then
        echo "Error: Unexpected extra argument '$1'" >&2
        usage >&2
        exit 1
      fi
      EXPLICIT_VERSION="$1"
      shift
      ;;
  esac
done

# Ensure we run from repository root
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
if [[ -z "$REPO_ROOT" ]]; then
  echo "Error: Must be run inside a git repository." >&2
  exit 1
fi
cd "$REPO_ROOT"

# Compute or validate YYYY.M.N version (no leading zeros on month or release integer)
compute_next_version() {
  local year month max_n tag n
  year="$(date +%Y)"
  month="$(date +%-m)"
  max_n=0

  while IFS= read -r tag; do
    [[ -z "$tag" ]] && continue
    n="${tag##*.}"
    if [[ "$n" =~ ^[0-9]+$ ]] && (( n > max_n )); then
      max_n="$n"
    fi
  done < <(git tag --list "${year}.${month}.*")

  echo "${year}.${month}.$((max_n + 1))"
}

if [[ -n "$EXPLICIT_VERSION" ]]; then
  VERSION="$EXPLICIT_VERSION"
else
  VERSION="$(compute_next_version)"
fi

if [[ ! "$VERSION" =~ ^[0-9]{4}\.([1-9]|1[0-2])\.[1-9][0-9]*$ ]]; then
  echo "Error: Invalid version '$VERSION'. Expected YYYY.M.N with no leading zeros (e.g. 2026.12.1, 2027.1.1)." >&2
  exit 1
fi

if git rev-parse -q --verify "refs/tags/${VERSION}" >/dev/null; then
  echo "Error: Git tag '${VERSION}' already exists." >&2
  exit 1
fi

BRANCH="$(git symbolic-ref --quiet --short HEAD || echo "HEAD")"

if [[ "$DRY_RUN" == true ]]; then
  echo "[dry-run] Branch:  ${BRANCH}"
  echo "[dry-run] Version: ${VERSION}"
  if [[ -f "$MANIFEST_PATH" ]]; then
    echo "[dry-run] Would update ${MANIFEST_PATH} -> \"version\": \"${VERSION}\""
  else
    echo "[dry-run] Note: ${MANIFEST_PATH} does not exist yet (will be required before cutting a real release)."
  fi
  echo "[dry-run] Would commit: Release ${VERSION}"
  echo "[dry-run] Would tag:    ${VERSION}"
  exit 0
fi

# Guardrails for real release
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Error: Working tree is not clean. Commit or stash changes before cutting a release." >&2
  exit 1
fi

if [[ ! -f "$MANIFEST_PATH" ]]; then
  echo "Error: ${MANIFEST_PATH} not found. Cannot cut a release before the integration manifest exists." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required to safely update ${MANIFEST_PATH}." >&2
  exit 1
fi

python3 - "$MANIFEST_PATH" "$VERSION" <<'PY'
import json
import sys
from pathlib import Path

manifest_path = Path(sys.argv[1])
version = sys.argv[2]

data = json.loads(manifest_path.read_text(encoding="utf-8"))
data["version"] = version
manifest_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY

git add "$MANIFEST_PATH"
git commit -m "Release ${VERSION}"
git tag -a "${VERSION}" -m "Release ${VERSION}"

cat <<EOF

Local release ${VERSION} created (commit + annotated tag). Nothing was pushed.

Next steps (Human Action):
  1. Review the release commit:
       git show --stat HEAD
  2. Push branch and tag to GitHub:
       git push origin ${BRANCH}
       git push origin ${VERSION}
  3. Create and publish the GitHub Release for tag '${VERSION}'.
EOF
