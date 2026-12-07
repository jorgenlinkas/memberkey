#!/usr/bin/env bash
# Push the local MemberKey HA / HACS scaffold to github.com/jorgenlinkas/memberkey
#
# Prerequisites (on the machine where you run this):
#   - git
#   - write access to https://github.com/jorgenlinkas/memberkey
#   - auth via one of:
#       gh auth login
#       OR GIT_ASKPASS / credential helper already set up
#       OR HTTPS remote with a PAT that can push
#
# Usage:
#   ./push-to-github.sh
#   REMOTE_URL=https://github.com/jorgenlinkas/memberkey.git ./push-to-github.sh
#   BRANCH=main ./push-to-github.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

REMOTE_NAME="${REMOTE_NAME:-origin}"
REMOTE_URL="${REMOTE_URL:-https://github.com/jorgenlinkas/memberkey.git}"
BRANCH="${BRANCH:-main}"

echo "==> Repo:     $ROOT"
echo "==> Remote:   $REMOTE_NAME → $REMOTE_URL"
echo "==> Branch:   $BRANCH"
echo

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "error: not a git repository: $ROOT" >&2
  exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
  echo "error: working tree is dirty. Commit or stash first:" >&2
  git status --short >&2
  exit 1
fi

current="$(git branch --show-current)"
if [[ "$current" != "$BRANCH" ]]; then
  echo "==> Checking out $BRANCH (was on $current)"
  git checkout "$BRANCH"
fi

if git remote get-url "$REMOTE_NAME" >/dev/null 2>&1; then
  existing="$(git remote get-url "$REMOTE_NAME")"
  if [[ "$existing" != "$REMOTE_URL" ]]; then
    echo "==> Updating remote $REMOTE_NAME"
    echo "    was: $existing"
    echo "    now: $REMOTE_URL"
    git remote set-url "$REMOTE_NAME" "$REMOTE_URL"
  else
    echo "==> Remote $REMOTE_NAME already points at $REMOTE_URL"
  fi
else
  echo "==> Adding remote $REMOTE_NAME"
  git remote add "$REMOTE_NAME" "$REMOTE_URL"
fi

# Prefer gh credentials when available (avoids interactive username prompt).
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  echo "==> Using GitHub CLI credentials (gh auth setup-git)"
  gh auth setup-git
fi

echo "==> HEAD: $(git rev-parse --short HEAD) — $(git log -1 --pretty=%s)"
echo "==> Pushing $BRANCH → $REMOTE_NAME ..."
git push -u "$REMOTE_NAME" "$BRANCH"

echo
echo "==> Verifying custom_components/memberkey on remote default branch"
git ls-remote --heads "$REMOTE_NAME" "$BRANCH"
git ls-tree -d --name-only "origin/$BRANCH" 2>/dev/null \
  || git fetch "$REMOTE_NAME" "$BRANCH" >/dev/null
git ls-tree -r --name-only "$REMOTE_NAME/$BRANCH" | grep -E '^custom_components/memberkey/' | head -20

echo
echo "Done."
echo "Clone URL:  $REMOTE_URL"
echo "HACS:       Custom repositories → $REMOTE_URL (strip .git) → Integration → MemberKey"
echo "            https://github.com/jorgenlinkas/memberkey"
