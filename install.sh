#!/usr/bin/env bash
# Install or remove the speckit-review skill and its agents for oh-my-pi (omp).
#
# The default is to symlink, so a `git pull` in this repository updates the
# installed skill. Nothing outside the omp agent directory is touched.
#
# Usage:
#   ./install.sh [--copy] [--force] [--dir <omp agent dir>] [--dry-run]
#   ./install.sh --uninstall [--dir <omp agent dir>] [--dry-run]
#
#   --copy     copy the files instead of linking them
#   --force    replace a real file or directory that is in the way; it is
#              moved to <omp agent dir>/.speckit-review-backup/, not deleted
#   --dir      the omp agent directory (default: asked from omp, else ~/.omp/agent)
#   --dry-run  show what would happen

set -euo pipefail

usage() {
  sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
}

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode="link"
action="install"
force=0
dry_run=0
agent_dir=""

while [ $# -gt 0 ]; do
  case "$1" in
    --copy) mode="copy" ;;
    --force) force=1 ;;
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

skill_names="speckit-review speckit-review-feedback"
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

# What may be replaced without asking:
#   - a link, wherever it points. A link holds no content, so nothing is lost.
#     This covers a link left behind by another clone or worktree of this
#     repository.
#   - a copy made by --copy. It carries a marker file.
# A real file or directory without the marker is the user's. It is replaced
# only with --force, and then it is moved to a backup directory.
is_copy() {
  local path="$1"
  [ -f "$path/.speckit-review-copy" ] || [ -f "$path.speckit-review-copy" ]
}

describe() {
  local path="$1"
  if [ -L "$path" ]; then
    echo "a link to $(readlink "$path")"
  elif [ -d "$path" ]; then
    echo "a directory"
  else
    echo "a file"
  fi
}

# Backups go outside skills/ and agents/. A backup left inside them would be
# discovered by omp as a second skill or agent with the same name.
backup_root="$agent_dir/.speckit-review-backup/$(date +%Y%m%d-%H%M%S)"

clear_destination() {
  local dst="$1" kind="$2"
  if [ ! -e "$dst" ] && [ ! -L "$dst" ]; then
    return 0
  fi
  if [ -L "$dst" ]; then
    case "$(readlink "$dst")" in
      "$repo_root"/*) ;;
      *) echo "note: replacing $dst, which was $(describe "$dst")" ;;
    esac
    run rm "$dst"
  elif is_copy "$dst"; then
    run rm -rf "$dst" "$dst.speckit-review-copy"
  elif [ "$force" -eq 1 ]; then
    run mkdir -p "$backup_root/$kind"
    run mv "$dst" "$backup_root/$kind/"
    echo "note: moved the existing $(basename "$dst") to $backup_root/$kind/"
  else
    {
      echo "error: $dst is in the way."
      echo "  It is $(describe "$dst"), and this script did not create it."
      echo "  It is probably an earlier manual copy of the skill."
      echo "  To replace it, run:  $0 --force"
      echo "  That moves it to $agent_dir/.speckit-review-backup/ and installs the link."
    } >&2
    exit 1
  fi
}

place() {
  local src="$1" dst="$2" kind="$3"
  clear_destination "$dst" "$kind"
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
  if [ -L "$dst" ]; then
    run rm "$dst"
    echo "removed $dst"
  elif is_copy "$dst"; then
    run rm -rf "$dst" "$dst.speckit-review-copy"
    echo "removed $dst"
  elif [ -e "$dst" ]; then
    echo "kept $dst ($(describe "$dst") that this script did not create)"
  fi
}

if [ "$action" = "uninstall" ]; then
  for name in $skill_names; do
    remove "$agent_dir/skills/$name"
  done
  for src in "$agents_src"/*.md; do
    remove "$agents_dst/$(basename "$src")"
  done
  exit 0
fi

run mkdir -p "$agent_dir/skills" "$agents_dst"
for name in $skill_names; do
  place "$repo_root/skills/$name" "$agent_dir/skills/$name" skills
  echo "skill  -> $agent_dir/skills/$name"
done
for src in "$agents_src"/*.md; do
  place "$src" "$agents_dst/$(basename "$src")" agents
  echo "agent  -> $agents_dst/$(basename "$src")"
done

cat <<EOF

Installed ($mode) into $agent_dir.

Next:
  1. Merge config/roles.example.yml into $agent_dir/config.yml and set your models.
  2. In a Spec Kit project, run:  /skill:speckit-review
  3. Give feedback on findings:    /skill:speckit-review-feedback F2 wrong: <why>
EOF
