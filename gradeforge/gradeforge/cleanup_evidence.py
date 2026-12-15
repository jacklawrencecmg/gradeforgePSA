#!/usr/bin/env python3
"""Clean up old evidence files to free disk space. Removes evidence older than N days."""
import shutil
import os
import time
from pathlib import Path

def cleanup_evidence(data_dir: str | Path = None, days_to_keep: int = 7):
    """Remove evidence files older than days_to_keep days."""
    if data_dir is None:
        data_dir = Path(__file__).parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    evidence_dir = data_dir / "evidence"
    if not evidence_dir.exists():
        print(f"Evidence directory not found: {evidence_dir}")
        return 0

    cutoff_time = time.time() - (days_to_keep * 86400)
    removed_count = 0
    freed_bytes = 0

    for analysis_dir in evidence_dir.iterdir():
        if not analysis_dir.is_dir():
            continue

        mtime = analysis_dir.stat().st_mtime
        if mtime < cutoff_time:
            size = sum(f.stat().st_size for f in analysis_dir.rglob('*') if f.is_file())
            try:
                shutil.rmtree(analysis_dir)
                removed_count += 1
                freed_bytes += size
                print(f"Removed {analysis_dir.name} ({size / 1024 / 1024:.1f} MB)")
            except Exception as e:
                print(f"Failed to remove {analysis_dir.name}: {e}")

    print(f"\nCleaned up {removed_count} old analyses, freed {freed_bytes / 1024 / 1024 / 1024:.2f} GB")
    return freed_bytes

if __name__ == "__main__":
    import sys
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    cleanup_evidence(days_to_keep=days)
