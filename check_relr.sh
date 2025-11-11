#!/usr/bin/env bash
set -euo pipefail

# check_relr.sh
# Recursively walk a directory (or single file) and list ELF files that do NOT have the RELR dynamic tag.
# Prints: <path>\t<size_bytes>\t<size_human_if_available>

usage() {
  cat <<EOF
Usage: $0 [path]
If no path is given, current directory is searched.
Requires: readelf (from binutils). 
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

TARGET=${1:-.}

if ! command -v readelf >/dev/null 2>&1; then
  echo "error: readelf not found in PATH" >&2
  exit 2
fi

# process a single file: if it's an ELF file but has no RELR dynamic tag, print it
process_file() {
  local f="$1"
  # only regular files
  if [ ! -f "$f" ]; then
    return
  fi

  # check if ELF: readelf -h returns 0 for ELF files
  if ! readelf -h -- "$f" >/dev/null 2>&1; then
    return
  fi

  # check for RELR in dynamic entries
  if readelf -d -- "$f" 2>/dev/null | grep -q 'RELR'; then
    # has RELR -> ok
    return
  fi

  # No RELR: print file and its size
  local size_bytes
  size_bytes=$(stat -c%s -- "$f" 2>/dev/null || echo 0)
  local size_hr
  if command -v numfmt >/dev/null 2>&1; then
    size_hr=$(numfmt --to=iec-i --suffix=B "$size_bytes" 2>/dev/null || echo "${size_bytes}B")
  else
    size_hr="${size_bytes}"
  fi
  printf '%s\t%s\t%s\n' "$f" "$size_bytes" "$size_hr"
}

if [ -f "$TARGET" ]; then
  process_file "$TARGET"
  exit 0
fi

# if it's not a directory or file
if [ ! -d "$TARGET" ]; then
  echo "error: target '$TARGET' is not a file or directory" >&2
  exit 3
fi

# Walk files safely (handles spaces/newlines in names)
find "$TARGET" -type f -print0 | while IFS= read -r -d '' f; do
  process_file "$f"
done
