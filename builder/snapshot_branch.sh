#!/usr/bin/env bash
# Run from the Builder checkout. Only the private build-state branch is writable here.
set -euo pipefail

repo="${RUNNER_TEMP:?}/cp-archive-state"
state="$repo/.training-state"
branch=build-state
remote_git() {
  git -c credential.helper='!gh auth git-credential' "$@"
}

check_state() {
  if [[ -L "$state" || ! -s "$state/state.enc" || ! -f "$state/state.enc" ]] ||
     [[ -n "$(find "$state" -type l -print -quit)" ]]; then
    echo "Invalid or incomplete encrypted snapshot. Check build-state and backups." >&2
    exit 1
  fi
}

case "${1:-}" in
  prepare)
    url=$(git -C archives remote get-url origin)
    # Only exit code 2 means the branch is absent. Never bootstrap on a network error.
    test ! -e "$repo"
    if remote_git ls-remote --exit-code --heads "$url" "refs/heads/$branch" >/dev/null; then
      remote_git clone --quiet --depth 1 --branch "$branch" "$url" "$repo"
      if [[ "$(git -C "$repo" ls-tree --name-only HEAD)" != .training-state ]]; then
        echo "Expected a dedicated build-state branch containing only .training-state/." >&2
        exit 1
      fi
      check_state
    else
      status=$?
      if [[ $status != 2 ]]; then exit "$status"; fi
      git init --quiet --initial-branch="$branch" "$repo"
      git -C "$repo" remote add origin "$url"
      if [[ -e archives/.training-state || -L archives/.training-state ]]; then
        cp -a archives/.training-state "$state"
        check_state
        echo "Using the existing encrypted snapshots from main for initial migration."
      elif [[ -e pages-repo/data/index.json ]]; then
        echo "Published site has no snapshot source. Restore build-state before deploying." >&2
        exit 1
      fi
    fi
    ;;
  publish)
    check_state
    git -C "$repo" add -- .training-state/
    if git -C "$repo" diff --cached --quiet; then exit 0; fi
    git -C "$repo" -c user.name='cp-archive[bot]' -c user.email='cp-archive[bot]@users.noreply.github.com' \
      commit --quiet -m "Update encrypted archive snapshots"
    remote_git -C "$repo" push --quiet origin "HEAD:refs/heads/$branch"
    ;;
  *)
    echo "Usage: bash builder/snapshot_branch.sh prepare|publish" >&2
    exit 2
    ;;
esac
