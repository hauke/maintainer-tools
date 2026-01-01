#!/usr/bin/env python3
"""
find_patches.py - find .patch files and output CSV of patch path and subject

Usage examples:
  python3 find_patches.py tmp_test_a tmp_test_b -o patches.csv
  python3 find_patches.py /path/to/dir --no-recursive

The script searches for files ending in `.patch` (recursively by default),
extracts the "Subject:" header from each patch (or falls back to a sensible
first line), and writes a CSV with two columns: path,subject.
"""

from __future__ import annotations
import argparse
import csv
import os
import sys
import subprocess
import shutil
from typing import Iterable, List, Dict
import re


def find_patch_files(paths: List[str], recursive: bool = True) -> Iterable[str]:
    for path in paths:
        if os.path.isfile(path) and path.endswith('.patch'):
            yield os.path.abspath(path)
        elif os.path.isdir(path):
            if recursive:
                for root, _dirs, files in os.walk(path):
                    for f in files:
                        if f.endswith('.patch'):
                            yield os.path.join(root, f)
            else:
                for f in os.listdir(path):
                    if f.endswith('.patch') and os.path.isfile(os.path.join(path, f)):
                        yield os.path.join(path, f)
        else:
            # not found, ignore
            continue


def sanitize_subject(s: str) -> str:
    """Remove leading [PATCH ...] prefixes from the subject (case-insensitive)."""
    # Remove patterns like: [PATCH], [PATCH v2], [PATCH 1/2], [PATCH 1/2]:, etc.
    s = re.sub(r'^\s*\[PATCH(?:[^\]]*)\]\s*[:\-]?\s*', '', s, flags=re.I)
    return s.strip()


def extract_subject_from_file(path: str) -> str:
    """Extract the Subject: header, joining folded continuation lines.

    RFC 2822 header folding uses lines starting with whitespace as continuations.
    Return empty string if no Subject header is present.
    """
    try:
        with open(path, 'r', errors='replace') as fh:
            lines = fh.readlines()
    except Exception as exc:  # pragma: no cover - file access errors
        print(f"Warning: could not read {path}: {exc}", file=sys.stderr)
        return ''

    for i, line in enumerate(lines):
        if line.startswith('Subject:'):
            subj = line.split(':', 1)[1].rstrip('\n')
            # collect folded continuation lines (lines starting with space or tab)
            j = i + 1
            while j < len(lines) and (lines[j].startswith(' ') or lines[j].startswith('\t')):
                subj += ' ' + lines[j].strip()
                j += 1
            return sanitize_subject(subj.strip())

    # No Subject header -> return empty string
    return ''


def write_csv(rows: Iterable[tuple], outpath: str) -> None:
    """Write rows to CSV with header path,subject,commit,fixes,applied_fixes (fields may be empty)."""
    with open(outpath, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['path', 'subject', 'commit', 'fixes', 'applied_fixes'])
        for row in rows:
            # normalize rows to length 5
            if len(row) == 2:
                writer.writerow([row[0], row[1], '', '', ''])
            elif len(row) == 3:
                writer.writerow([row[0], row[1], row[2], '', ''])
            elif len(row) == 4:
                writer.writerow([row[0], row[1], row[2], row[3], ''])
            else:
                writer.writerow(row)


def build_commit_index(repo_path: str, rev_range: str | None = None) -> Dict[str, str]:
    """Build a mapping of sanitized subject (lowercased) -> commit hash for repo.
    Optionally limit the search to a revision range (e.g., 'v6.12...v6.19-rc3' or 'HEAD~1..HEAD')."""
    result: Dict[str, str] = {}
    cmd = ['git', '-C', repo_path, 'log']
    if rev_range:
        cmd.append(rev_range)
    cmd += ['--pretty=format:%H|%s']
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as exc:
        print(f"Warning: failed to run git log on {repo_path} {'('+rev_range+')' if rev_range else ''}: {exc}", file=sys.stderr)
        return result

    for line in out.stdout.splitlines():
        if '|' not in line:
            continue
        h, subj = line.split('|', 1)
        subj = sanitize_subject(subj).strip()
        if not subj:
            continue
        key = subj.lower()
        # keep the first (most recent) occurrence
        if key not in result:
            result[key] = h
    return result


def find_fix_commits(repo_path: str, target_commit_hash: str, rev_range: str | None = None) -> List[str]:
    """Return a list of commits in repo_path (optionally limited by rev_range) whose messages include
    a 'Fixes:' tag referencing the first 12 chars of target_commit_hash. Matches are case-insensitive.

    The returned commit hashes are full hashes (%%H from git log).
    """
    short = target_commit_hash[:12]
    cmd = ['git', '-C', repo_path, 'log']
    if rev_range:
        cmd.append(rev_range)
    # Search commit messages for 'Fixes: .*<short>' (case-insensitive)
    cmd += ['--pretty=format:%H', f'--grep=Fixes: .*{short}', '--regexp-ignore-case']
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError:
        # no matches or git error -> return empty list
        return []

    commits = [l.strip() for l in out.stdout.splitlines() if l.strip()]
    # unique and preserve order
    seen = set()
    res = []
    for c in commits:
        if c not in seen:
            seen.add(c)
            res.append(c)
    return res


def parse_args():
    p = argparse.ArgumentParser(description='Scan directories for .patch files and output CSV of path, subject, commit')
    p.add_argument('paths', nargs='+', help='Files or directories to scan (directories searched recursively by default)')
    p.add_argument('-o', '--output', default='patches.csv', help='Output CSV file (default: patches.csv)')
    p.add_argument('--no-recursive', dest='recursive', action='store_false', help='Do not search directories recursively')
    p.add_argument('--basename', action='store_true', help='Output only the patch basename instead of full path')
    p.add_argument('--repo', help='Path to a git repository to search for commits with matching subjects')
    p.add_argument('--rev-range', dest='rev_range', help="Limit git log to this revision range (e.g., 'v6.12...v6.19-rc3' or 'HEAD~1..HEAD')")
    p.add_argument('--find-fixes', dest='find_fixes', action='store_true', default=False, help='Search for Fixes commits (disabled by default)')
    p.add_argument('--replace-patches', dest='replace_patches', action='store_true', help='Replace patch files with built patches generated from matching commits in the repo')
    p.add_argument('--only-commit', dest='only_commit', help='Only replace patches for the given commit hash (full or short)')
    p.add_argument('--no-backup', dest='backup', action='store_false', default=True, help='Do not create a backup of original patch files when replacing')
    return p.parse_args()


def main():
    args = parse_args()

    commit_index: Dict[str, str] = {}
    if args.repo:
        commit_index = build_commit_index(args.repo, rev_range=args.rev_range)
        if commit_index:
            range_msg = f" range {args.rev_range}" if args.rev_range else ''
            ff_msg = ' (find-fixes enabled)' if args.find_fixes else ' (find-fixes disabled)'
            print(f"Indexed {len(commit_index)} commits from {args.repo}{range_msg}{ff_msg}")

    # First pass: collect all patch entries and pre-fill seen_commits with all target commits
    seen = set()
    entries = []
    for p in find_patch_files(args.paths, recursive=args.recursive):
        # avoid duplicates
        if p in seen:
            continue
        seen.add(p)
        subject = extract_subject_from_file(p)
        out_path = os.path.basename(p) if args.basename else os.path.abspath(p)
        commit_hash = ''
        if subject and commit_index:
            commit_hash = commit_index.get(subject.lower(), '')
        entries.append({'path': out_path, 'subject': subject, 'commit': commit_hash})

    # Prefill seen_commits with all target commits (do not include fixes)
    seen_commits = {e['commit'] for e in entries if e['commit']}

    # Second pass: for each entry, find fixes and classify them using the prefilled seen_commits
    rows = []
    for e in entries:
        out_path = e['path']
        subject = e['subject']
        commit_hash = e['commit']
        fixes = []
        if commit_hash and args.repo and args.find_fixes:
            fixes = find_fix_commits(args.repo, commit_hash, rev_range=args.rev_range)
        # classify fixes: if a fix commit is in seen_commits, it goes to applied_fixes,
        # otherwise it goes to fixes. DO NOT add fixes to seen_commits here.
        fixes_list = []
        applied_list = []
        for f in fixes:
            if f in seen_commits:
                applied_list.append(f)
            else:
                fixes_list.append(f)
        fixes_field = ';'.join(fixes_list) if fixes_list else ''
        applied_fixes_field = ';'.join(applied_list) if applied_list else ''
        rows.append((out_path, subject, commit_hash, fixes_field, applied_fixes_field))

    # Sort rows by filename (basename), case-insensitive, then by full path to break ties
    rows.sort(key=lambda r: (os.path.basename(r[0]).lower(), r[0].lower()))

    # Optionally replace patch files with git-formatted patches from the repo
    if args.replace_patches:
        if not args.repo:
            print("Error: --replace-patches requires --repo to be set", file=sys.stderr)
        else:
            for r in rows:
                path, _subject, commit_hash = r[0], r[1], r[2]
                if not commit_hash:
                    continue
                if args.only_commit and not commit_hash.startswith(args.only_commit):
                    continue
                print(f"Replacing patch {path} with commit {commit_hash} from {args.repo}")
                try:
                    proc = subprocess.run([
                        'git', '-C', args.repo, 'format-patch', commit_hash, '-1', '-k', '--stdout'
                    ], capture_output=True, text=True, check=False)
                except Exception as exc:
                    print(f"Warning: failed to run git format-patch for {commit_hash}: {exc}", file=sys.stderr)
                    continue
                if proc.returncode != 0:
                    print(f"Warning: git format-patch failed for {commit_hash}: {proc.stderr.strip()}", file=sys.stderr)
                    continue
                # Backup original file if requested
                if os.path.exists(path) and args.backup:
                    bak = path + '.orig'
                    try:
                        shutil.copy2(path, bak)
                        print(f"Backed up original {path} -> {bak}")
                    except Exception as exc:
                        print(f"Warning: failed to backup {path}: {exc}", file=sys.stderr)
                        continue
                # Ensure output directory exists
                d = os.path.dirname(path)
                if d and not os.path.exists(d):
                    try:
                        os.makedirs(d, exist_ok=True)
                    except Exception as exc:
                        print(f"Warning: failed to create directory {d}: {exc}", file=sys.stderr)
                        continue
                # Write stdout to file
                try:
                    with open(path, 'w', newline='') as fh:
                        fh.write(proc.stdout)
                    print(f"Wrote formatted patch to {path}")
                except Exception as exc:
                    print(f"Warning: failed to write patch to {path}: {exc}", file=sys.stderr)

    write_csv(rows, args.output)
    print(f"Wrote {len(rows)} entries to {args.output}")


if __name__ == '__main__':
    main()
