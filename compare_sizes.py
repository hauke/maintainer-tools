#!/usr/bin/env python3
"""Compare file sizes between two directory trees.

Usage: compare_sizes.py DIR_A DIR_B

The script compares all files under DIR_A and DIR_B by their relative path.
It reports:
 - files only in DIR_A (removed)
 - files only in DIR_B (added)
 - files present in both but with different sizes, showing size in A, size in B,
   signed delta (B - A) and absolute delta. Results are ordered by absolute
   size change (largest first).

Exit code: 0 on success.
"""
import argparse
import os
import sys
from typing import Dict, Tuple, List


def scan_dir(root: str) -> Dict[str, int]:
    """Return dict mapping relative file path -> size in bytes."""
    out = {}
    root = os.path.abspath(root)
    for dirpath, dirs, files in os.walk(root):
        for f in files:
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, root)
            try:
                size = os.path.getsize(full)
            except OSError:
                # If file can't be read, skip it
                continue
            out[rel] = size
    return out


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n/1024**(('B','KB','MB','GB','TB').index(unit)):.1f}{unit}"
    return f"{n}B"


def md_escape(s: str) -> str:
    """Escape characters that break Markdown tables (simple)."""
    return s.replace("|", "\\|")


def main(argv: List[str]):
    p = argparse.ArgumentParser(description="Compare file sizes between two directory trees")
    p.add_argument("dir_a")
    p.add_argument("dir_b")
    p.add_argument("--min-diff", type=int, default=1, help="minimum absolute byte difference to report (default 1)")
    p.add_argument("--human", action="store_true", help="show human-readable sizes")
    args = p.parse_args(argv)

    if not os.path.isdir(args.dir_a):
        print(f"ERROR: {args.dir_a} is not a directory", file=sys.stderr)
        return 2
    if not os.path.isdir(args.dir_b):
        print(f"ERROR: {args.dir_b} is not a directory", file=sys.stderr)
        return 2

    a = scan_dir(args.dir_a)
    b = scan_dir(args.dir_b)

    only_a = sorted([k for k in a.keys() - b.keys()])
    only_b = sorted([k for k in b.keys() - a.keys()])

    diffs: List[Tuple[str, int, int, int]] = []
    for k in sorted(a.keys() & b.keys()):
        sa = a[k]
        sb = b[k]
        if sa != sb:
            delta = sb - sa
            if abs(delta) >= args.min_diff:
                diffs.append((k, sa, sb, delta))

    # sort diffs by absolute change descending
    diffs.sort(key=lambda t: abs(t[3]), reverse=True)

    # Print summary as Markdown
    print(f"# Comparison: {len(a)} files in A, {len(b)} files in B")

    if only_a:
        print()
        print("## Only in A (missing in B)")
        print()
        print("| Path | Size |")
        print("|---|---:|")
        for k in only_a:
            s = a[k]
            stext = human(s) if args.human else str(s)
            print(f"| {md_escape(k)} | {stext} |")

    if only_b:
        print()
        print("## Only in B (new in B)")
        print()
        print("| Path | Size |")
        print("|---|---:|")
        for k in only_b:
            s = b[k]
            stext = human(s) if args.human else str(s)
            print(f"| {md_escape(k)} | {stext} |")

    if diffs:
        print()
        print("## Size differences (sorted by absolute change)")
        print()
        print("| Path | Size_A | Size_B | Delta (B-A) |")
        print("|---|---:|---:|---:|")
        for k, sa, sb, delta in diffs:
            sa_text = human(sa) if args.human else str(sa)
            sb_text = human(sb) if args.human else str(sb)
            delta_text = f"{delta:+d}"
            print(f"| {md_escape(k)} | {sa_text} | {sb_text} | {delta_text} |")
    else:
        print()
        print("**No differing file sizes found.**")

    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
