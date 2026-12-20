"""Real-time analysis progress tracking for the UI."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

from .cv.view_analysis import CHECKS


@dataclass
class StageProgress:
    """Progress of a single analysis stage."""
    name: str
    status: str = "pending"  # pending, processing, completed, failed, unable_to_assess
    message: str = ""
    error: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.started_at and self.completed_at:
            return self.completed_at - self.started_at
        return None


@dataclass
class AnalysisProgress:
    """Real-time progress of a card analysis."""
    analysis_id: str
    created_at: float = field(default_factory=time.time)
    start_time: Optional[float] = None
    total_photos: int = 0
    photos_processed: int = 0
    total_features: int = len(CHECKS)
    features_evaluated: int = 0
    stages: list[StageProgress] = field(default_factory=list)
    overall_progress: float = 0.0  # 0-100
    current_stage: Optional[str] = None
    is_complete: bool = False  # job persisted, independent of evidence sufficiency
    grading_status: Optional[str] = None
    is_failed: bool = False
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "analysis_id": self.analysis_id,
            "created_at": datetime.fromtimestamp(self.created_at).isoformat(),
            "start_time": datetime.fromtimestamp(self.start_time).isoformat() if self.start_time else None,
            "elapsed_seconds": time.time() - self.start_time if self.start_time else 0,
            "total_photos": self.total_photos,
            "photos_processed": self.photos_processed,
            "total_features": self.total_features,
            "features_evaluated": self.features_evaluated,
            "stages": [asdict(s) for s in self.stages],
            "overall_progress": round(self.overall_progress, 1),
            "current_stage": self.current_stage,
            "is_complete": self.is_complete,
            "grading_status": self.grading_status,
            "is_failed": self.is_failed,
            "error_message": self.error_message,
        }


class ProgressTracker:
    """Tracks analysis progress and provides API for status queries."""

    def __init__(self):
        self._progress_map: dict[str, AnalysisProgress] = {}
        self._cleanup_threshold = 3600  # Keep progress for 1 hour

    def create_progress(self, total_photos: int = 2) -> str:
        """Create a new progress tracker, return analysis_id."""
        self.cleanup_old()
        analysis_id = uuid.uuid4().hex
        self._progress_map[analysis_id] = AnalysisProgress(
            analysis_id=analysis_id,
            total_photos=total_photos,
            start_time=time.time(),
        )
        # Initialize standard stages
        stages = [
            "Photo Validation",
            "Image Optimization",
            "Card identification",
            "Centering Analysis",
            "Corner Analysis",
            "Edge Analysis",
            "Surface Analysis",
            "Structural Integrity",
            "Additional Defect Detection",
            "Projected PSA Grade Calculation",
            "Confidence Score Calculation",
            "Generating Comprehensive Report",
        ]
        self._progress_map[analysis_id].stages = [StageProgress(name=s) for s in stages]
        return analysis_id

    def get_progress(self, analysis_id: str) -> Optional[AnalysisProgress]:
        """Get current progress for an analysis."""
        return self._progress_map.get(analysis_id)

    def start_stage(self, analysis_id: str, stage_name: str):
        """Mark a stage as starting."""
        prog = self._progress_map.get(analysis_id)
        if not prog:
            return

        # Find or create the stage
        stage = None
        for s in prog.stages:
            if s.name == stage_name:
                stage = s
                break

        if not stage:
            stage = StageProgress(name=stage_name)
            prog.stages.append(stage)

        stage.status = "processing"
        stage.started_at = time.time()
        prog.current_stage = stage_name
        self._update_progress(analysis_id)

    def complete_stage(self, analysis_id: str, stage_name: str, message: str = "", *, status: str = "completed"):
        """Mark a stage as completed."""
        prog = self._progress_map.get(analysis_id)
        if not prog:
            return

        for s in prog.stages:
            if s.name == stage_name:
                s.status = status
                s.completed_at = time.time()
                s.message = message
                break

        self._update_progress(analysis_id)

    def fail_stage(self, analysis_id: str, stage_name: str, error: str):
        """Mark a stage as failed."""
        prog = self._progress_map.get(analysis_id)
        if not prog:
            return

        for s in prog.stages:
            if s.name == stage_name:
                s.status = "failed"
                s.completed_at = time.time()
                s.error = error
                break

        prog.is_failed = True
        prog.error_message = f"Failed at {stage_name}: {error}"
        self._update_progress(analysis_id)

    def update_metrics(self, analysis_id: str, photos_processed: int = None, features_evaluated: int = None):
        """Update processing metrics."""
        prog = self._progress_map.get(analysis_id)
        if not prog:
            return

        if photos_processed is not None:
            prog.photos_processed = min(photos_processed, prog.total_photos)
        if features_evaluated is not None:
            prog.features_evaluated = min(features_evaluated, prog.total_features)

        self._update_progress(analysis_id)

    def complete_analysis(self, analysis_id: str):
        """Mark analysis as complete."""
        prog = self._progress_map.get(analysis_id)
        if not prog:
            return

        prog.is_complete = True
        prog.overall_progress = 100.0

        # A persisted report does not certify an unfinished measurement.
        for s in prog.stages:
            if s.status == "processing":
                s.status = "unable_to_assess"
                s.completed_at = time.time()

    def _update_progress(self, analysis_id: str):
        """Recalculate overall progress."""
        prog = self._progress_map.get(analysis_id)
        if not prog:
            return

        if not prog.stages:
            return
        completed = sum(1 for s in prog.stages if s.status in ("completed", "warning", "unable_to_assess"))
        # Inspections dominate elapsed time. Count measured captures as they
        # finish, leaving the last portion for grading and persistence.
        fraction = prog.photos_processed / max(1, prog.total_photos)
        prog.overall_progress = min(99., 75. * fraction + 25. * completed / len(prog.stages))

    def cleanup_old(self):
        """Remove progress data older than threshold."""
        cutoff = time.time() - self._cleanup_threshold
        to_remove = [aid for aid, prog in self._progress_map.items() if prog.created_at < cutoff]
        for aid in to_remove:
            del self._progress_map[aid]


# Global progress tracker
_tracker = ProgressTracker()


def get_progress_tracker() -> ProgressTracker:
    """Get the global progress tracker."""
    return _tracker
