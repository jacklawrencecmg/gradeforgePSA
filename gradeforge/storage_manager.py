"""Automatic storage management: monitor disk space and cleanup old evidence periodically."""
from __future__ import annotations

import os
import re
import shutil
import time
import threading
from pathlib import Path
from datetime import datetime, timedelta


class StorageManager:
    """Background service that monitors and manages disk space."""

    def __init__(self, data_dir: Path | None = None, cleanup_interval_hours: int = 1,
                 min_free_mb: int = 500, days_to_keep: int = 7):
        """
        Args:
            data_dir: Path to data directory (default: ../data relative to this file)
            cleanup_interval_hours: How often to check disk space (default: 1 hour)
            min_free_mb: Keep this much free space (default: 500 MB)
            days_to_keep: Retain evidence for this many days (default: 7)
        """
        if data_dir is None:
            data_dir = Path(os.environ.get("GRADEFORGE_DATA_DIR") or Path(__file__).parent.parent / "data")
        self.data_dir = Path(data_dir)
        self.evidence_dir = self.data_dir / "evidence"
        self.cleanup_interval = cleanup_interval_hours * 3600
        self.min_free_mb = min_free_mb
        self.days_to_keep = days_to_keep
        self.thread = None
        self.running = False
        self.stats = {"cleanups": 0, "removed_analyses": 0, "freed_mb": 0}

    def _get_disk_space(self) -> tuple[float, float]:
        """Returns (free_mb, used_mb) for the data directory."""
        if not hasattr(os, 'statvfs'):
            return (float('inf'), 0)  # Can't check on Windows

        try:
            stat = os.statvfs(str(self.data_dir))
            free_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024)
            used_mb = ((stat.f_blocks - stat.f_bavail) * stat.f_frsize) / (1024 * 1024)
            return (free_mb, used_mb)
        except Exception:
            return (float('inf'), 0)

    def cleanup_old_evidence(self, force: bool = False) -> dict:
        """Remove evidence older than days_to_keep days. Returns stats."""
        if self.evidence_dir.is_symlink() or not self.evidence_dir.is_dir():
            return {"removed": 0, "freed_mb": 0, "reason": "evidence dir not found"}

        free_mb, used_mb = self._get_disk_space()

        # Only cleanup if forced or disk is running low
        if not force and free_mb > self.min_free_mb:
            return {"removed": 0, "freed_mb": 0, "reason": f"disk ok ({free_mb:.0f}MB free)"}

        cutoff_time = time.time() - (self.days_to_keep * 86400)
        removed = 0
        freed_mb = 0

        try:
            # Sort by mtime to remove oldest first
            analyses = sorted(
                [d for d in self.evidence_dir.iterdir()
                 if not d.is_symlink() and d.is_dir() and re.fullmatch(r"[0-9a-f]{12}", d.name)],
                key=lambda d: d.stat().st_mtime
            )

            for analysis_dir in analyses:
                if free_mb > self.min_free_mb * 1.5:  # Stop once we have comfortable space
                    break

                if analysis_dir.stat().st_mtime < cutoff_time:
                    size_mb = sum(f.stat().st_size for f in analysis_dir.rglob('*') if not f.is_symlink() and f.is_file()) / (1024 * 1024)
                    try:
                        shutil.rmtree(analysis_dir)
                        removed += 1
                        freed_mb += size_mb
                        free_mb += size_mb
                        print(f"[GemGradeIQ] Cleaned expired evidence ({size_mb:.1f}MB)")
                    except Exception as e:
                        print(f"[GemGradeIQ] Failed to clean evidence: {type(e).__name__}")

            self.stats["cleanups"] += 1
            self.stats["removed_analyses"] += removed
            self.stats["freed_mb"] += freed_mb

            return {
                "removed": removed,
                "freed_mb": freed_mb,
                "free_mb": free_mb,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            print(f"[GemGradeIQ] Cleanup failed: {type(e).__name__}")
            return {"removed": 0, "freed_mb": 0, "error": type(e).__name__}

    def _cleanup_loop(self):
        """Background loop that periodically cleans up."""
        print(f"[GemGradeIQ] Storage manager started (check every {self.cleanup_interval}s)")
        while self.running:
            try:
                time.sleep(self.cleanup_interval)
                if self.running:
                    result = self.cleanup_old_evidence()
                    if result["removed"] > 0:
                        print(f"[GemGradeIQ] Auto-cleanup: removed {result['removed']} analyses, freed {result['freed_mb']:.1f}MB")
            except Exception as e:
                print(f"[GemGradeIQ] Cleanup loop error: {type(e).__name__}")

    def start(self):
        """Start the background cleanup thread."""
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._cleanup_loop, daemon=True)
        self.thread.start()

    def stop(self):
        """Stop the background cleanup thread."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)

    def status(self) -> dict:
        """Get current storage status and cleanup stats."""
        free_mb, used_mb = self._get_disk_space()
        return {
            "free_mb": free_mb,
            "used_mb": used_mb,
            "total_mb": free_mb + used_mb,
            "percent_used": (used_mb / (free_mb + used_mb) * 100) if (free_mb + used_mb) > 0 else 0,
            "evidence_dir_exists": self.evidence_dir.exists(),
            "running": self.running,
            "stats": self.stats,
            "config": {
                "min_free_mb": self.min_free_mb,
                "days_to_keep": self.days_to_keep,
                "cleanup_interval_hours": self.cleanup_interval / 3600
            }
        }


# Global instance
_manager: StorageManager | None = None


def get_storage_manager(data_dir: Path | None = None) -> StorageManager:
    """Get or create the global storage manager."""
    global _manager
    if _manager is None:
        _manager = StorageManager(data_dir)
        _manager.start()
    return _manager
