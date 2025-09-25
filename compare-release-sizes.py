import os
import sys

def normalize_filename(filename, version):
    # Remove the version string from the filename
    return filename.replace(version, "<VER>")

def collect_files(root, version):
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        # Ignore 'packages' and 'kmods' directories
        dirnames[:] = [d for d in dirnames if d not in ('packages', 'kmods')]
        for fname in filenames:
            full_path = os.path.join(dirpath, fname)
            rel_path = os.path.relpath(full_path, root)
            norm_rel_path = normalize_filename(rel_path, version)
            files[norm_rel_path] = os.path.getsize(full_path)
    return files

def compare_sizes(dir1, version1, dir2, version2, threshold):
    files1 = collect_files(dir1, version1)
    files2 = collect_files(dir2, version2)
    all_files = set(files1) | set(files2)
    results = []
    for f in all_files:
        size1 = files1.get(f)
        size2 = files2.get(f)
        if size1 is not None and size2 is not None:
            diff = size2 - size1
            if abs(diff) >= threshold:
                results.append((f, size1, size2, diff))
        elif size1 is not None:
            # Removed file
            if abs(size1) >= threshold:
                results.append((f, size1, None, -size1))
        elif size2 is not None:
            # New file
            if abs(size2) >= threshold:
                results.append((f, None, size2, size2))
    # Sort by absolute diff size, descending
    results.sort(key=lambda x: abs(x[3]), reverse=True)
    return results

def main():
    if len(sys.argv) < 5 or len(sys.argv) > 6:
        print("Usage: python compare-release-sizes.py <dir1> <version1> <dir2> <version2> [threshold]")
        sys.exit(1)
    dir1, version1, dir2, version2 = sys.argv[1:5]
    threshold = int(sys.argv[5]) if len(sys.argv) == 6 else 1024
    results = compare_sizes(dir1, version1, dir2, version2, threshold)
    print(f"{'File':80} {'Old Size':>12} {'New Size':>12} {'Diff':>12}")
    print("-" * 120)
    for f, s1, s2, diff in results:
        print(f"{f:80} {str(s1) if s1 is not None else '-':>12} {str(s2) if s2 is not None else '-':>12} {diff:>12}")

if __name__ == "__main__":
    main()