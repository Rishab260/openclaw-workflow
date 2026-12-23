#!/usr/bin/env bash
# Standardized git worktree lifecycle helper for OpenClaw engineering pipelines.
# Keeps the primary checkout untouched; isolates each writer in <repo>-worktrees/<ticket>-<agent>.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  worktree.sh create    <repo> <ticket_id> <agent> [base_ref]
  worktree.sh integrate <repo> <ticket_id> <base_ref> <branch1> [branch2 ...]
  worktree.sh list      <repo>
  worktree.sh cleanup   <repo> <ticket_id>
  worktree.sh prune     <repo>
EOF
  exit 2
}

cmd="${1:-}"
[[ -n "$cmd" ]] || usage
shift

repo_root() {
  local raw="${1:?repo path required}"
  git -C "$raw" rev-parse --show-toplevel
}

worktree_base() {
  local root="$1"
  printf '%s-worktrees\n' "$root"
}

validate_slug() {
  local val="$1" label="$2"
  if [[ ! "$val" =~ ^[A-Za-z0-9._-]+$ ]]; then
    echo "ERROR: invalid $label '$val' (allowed: A-Za-z0-9._-)" >&2
    exit 2
  fi
}

case "$cmd" in
  create)
    [[ $# -ge 3 && $# -le 4 ]] || usage
    root="$(repo_root "$1")"
    ticket="$2"
    agent="$3"
    base_ref="${4:-HEAD}"
    validate_slug "$ticket" "ticket_id"
    validate_slug "$agent" "agent"

    wt_dir="$(worktree_base "$root")/${ticket}-${agent}"
    branch="wt/${ticket}/${agent}"

    if [[ -e "$wt_dir" ]]; then
      echo "ERROR: worktree path already exists: $wt_dir" >&2
      exit 1
    fi
    mkdir -p "$(worktree_base "$root")"
    if git -C "$root" show-ref --verify --quiet "refs/heads/${branch}"; then
      git -C "$root" worktree add "$wt_dir" "$branch" >/dev/null
    else
      git -C "$root" worktree add -b "$branch" "$wt_dir" "$base_ref" >/dev/null
    fi
    printf '%s\n' "$wt_dir"
    ;;

  integrate)
    [[ $# -ge 4 ]] || usage
    root="$(repo_root "$1")"
    ticket="$2"
    base_ref="$3"
    shift 3
    validate_slug "$ticket" "ticket_id"

    wt_dir="$(worktree_base "$root")/${ticket}-integration"
    branch="wt/${ticket}/integration"
    mkdir -p "$(worktree_base "$root")"

    if [[ -d "$wt_dir" ]]; then
      git -C "$wt_dir" reset --hard "$base_ref" >/dev/null
    else
      if git -C "$root" show-ref --verify --quiet "refs/heads/${branch}"; then
        git -C "$root" branch -D "$branch" >/dev/null
      fi
      git -C "$root" worktree add -b "$branch" "$wt_dir" "$base_ref" >/dev/null
    fi

    for src in "$@"; do
      if ! git -C "$wt_dir" merge --no-ff --no-edit "$src" >/dev/null 2>&1; then
        git -C "$wt_dir" merge --abort >/dev/null 2>&1 || true
        echo "ERROR: merge conflict integrating '$src' into '$branch' ($wt_dir)" >&2
        exit 1
      fi
    done
    printf '%s\n' "$wt_dir"
    ;;

  list)
    [[ $# -eq 1 ]] || usage
    root="$(repo_root "$1")"
    git -C "$root" worktree list
    ;;

  cleanup)
    [[ $# -eq 2 ]] || usage
    root="$(repo_root "$1")"
    ticket="$2"
    validate_slug "$ticket" "ticket_id"

    base="$(worktree_base "$root")"
    prefix="${base}/${ticket}-"
    while IFS= read -r line; do
      wt="${line#worktree }"
      if [[ "$line" == "worktree "* && "$wt" == "${prefix}"* && "$wt" != "$root" ]]; then
        git -C "$root" worktree remove --force "$wt"
      fi
    done < <(git -C "$root" worktree list --porcelain)

    git -C "$root" worktree prune

    while IFS= read -r br; do
      [[ -n "$br" ]] && git -C "$root" branch -D "$br" >/dev/null
    done < <(git -C "$root" for-each-ref --format='%(refname:short)' "refs/heads/wt/${ticket}/*")

    rmdir "$base" 2>/dev/null || true
    echo "Cleaned worktrees and branches for ticket: $ticket"
    ;;

  prune)
    [[ $# -eq 1 ]] || usage
    root="$(repo_root "$1")"
    git -C "$root" worktree prune -v
    git -C "$root" worktree list
    ;;

  *)
    usage
    ;;
esac
