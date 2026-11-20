#!/usr/bin/env bash
# Install or remove the speckit-review skill and its agents for oh-my-pi (omp).
#
# The default is to symlink, so a `git pull` in this repository updates the
# installed skill. Nothing outside the omp agent directory is touched.
#
# Usage:
#   ./install.sh [--copy] [--dir <omp agent dir>] [--dry-run]
#   ./install.sh --uninstall [--dir <omp agent dir>] [--dry-run]

set -euo pipefail

usage() {
  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
}

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode="link"
action="install"
dry_run=0
agent_dir=""

while [ $# -gt 0 ]; do
  case "$1" in
    --copy) mode="copy" ;;
    --uninstall) action="uninstall" ;;
    --dry-run) dry_run=1 ;;
    --dir)
      [ $# -ge 2 ] || { echo "error: --dir needs a value" >&2; exit 2; }
      agent_dir="$2"
      shift
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

# Resolve the omp agent directory: --dir, then omp itself, then the documented
# environment override, then the default.
if [ -z "$agent_dir" ]; then
  if command -v omp >/dev/null 2>&1; then
    candidate="$(omp config path 2>/dev/null | head -n 1 || true)"
    # `omp config path` may print the config file or its directory.
    case "$candidate" in
      *.yml|*.yaml) candidate="$(dirname "$candidate")" ;;
    esac
    if [ -n "$candidate" ] && [ -d "$candidate" ]; then
      agent_dir="$candidate"
    fi
  fi
fi
if [ -z "$agent_dir" ]; then
  agent_dir="${PI_CODING_AGENT_DIR:-$HOME/.omp/agent}"
fi

skill_src="$repo_root/skills/speckit-review"
skill_dst="$agent_dir/skills/speckit-review"
agents_src="$repo_root/agents"
agents_dst="$agent_dir/agents"

run() {
  if [ "$dry_run" -eq 1 ]; then
    printf 'would run:'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

# Refuse to replace anything this script did not create: a real directory or
# file, or a symlink that points outside this repository.
is_ours() {
  local path="$1"
  [ -L "$path" ] || return 1
  case "$(readlink "$path")" in
    "$repo_root"/*) return 0 ;;
    *) return 1 ;;
  esac
}

# A copy made by --copy carries a marker file, so a later run can replace it.
is_copy() {
  local path="$1"
  [ -f "$path/.speckit-review-copy" ] || [ -f "$path.speckit-review-copy" ]
}

place() {
  local src="$1" dst="$2"
  if [ -e "$dst" ] || [ -L "$dst" ]; then
    if is_ours "$dst"; then
      run rm "$dst"
    elif is_copy "$dst"; then
      run rm -rf "$dst" "$dst.speckit-review-copy"
    else
      echo "error: $dst exists and was not installed by this script. Move it away and run again." >&2
      exit 1
    fi
  fi
  if [ "$mode" = "link" ]; then
    run ln -s "$src" "$dst"
  elif [ -d "$src" ]; then
    run cp -R "$src" "$dst"
    run touch "$dst/.speckit-review-copy"
  else
    run cp "$src" "$dst"
    run touch "$dst.speckit-review-copy"
  fi
}

remove() {
  local dst="$1"
  if is_ours "$dst"; then
    run rm "$dst"
    echo "removed $dst"
  elif is_copy "$dst"; then
    run rm -rf "$dst" "$dst.speckit-review-copy"
    echo "removed $dst"
  elif [ -e "$dst" ] || [ -L "$dst" ]; then
    echo "kept $dst (not installed by this script)"
  fi
}

if [ "$action" = "uninstall" ]; then
  remove "$skill_dst"
  for src in "$agents_src"/*.md; do
    remove "$agents_dst/$(basename "$src")"
  done
  exit 0
fi

run mkdir -p "$agent_dir/skills" "$agents_dst"
place "$skill_src" "$skill_dst"
echo "skill  -> $skill_dst"
for src in "$agents_src"/*.md; do
  place "$src" "$agents_dst/$(basename "$src")"
  echo "agent  -> $agents_dst/$(basename "$src")"
done

cat <<EOF

Installed ($mode) into $agent_dir.

Next:
  1. Merge config/roles.example.yml into $agent_dir/config.yml and set your models.
  2. In a Spec Kit project, run:  /skill:speckit-review
EOF
