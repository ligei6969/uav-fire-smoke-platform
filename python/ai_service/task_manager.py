"""Bounded single-GPU execution with durable task state and explicit restart recovery."""

import copy
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ai_service.api_config import ApiSettings
from ai_service.task_journal import MAX_STATE_BYTES, TaskJournal

LOGGER = logging.getLogger(__name__)
PENDING, RUNNING, COMPLETED, FAILED = "PENDING", "RUNNING", "COMPLETED", "FAILED"
TERMINAL_STATUSES = {COMPLETED, FAILED}
AnalyzeFunction = Callable[..., Dict[str, Any]]


class TaskCapacityError(RuntimeError):
    pass


@dataclass
class AnalysisTask:
    task_id: str
    status: str
    original_filename: str
    input_path: Path
    output_dir: Path
    error_message: Optional[str] = None
    summary: Optional[Dict[str, Any]] = None
    input_sha256: Optional[str] = None


class AnalysisTaskManager:
    def __init__(self, settings: ApiSettings, analyze_function: AnalyzeFunction) -> None:
        self.settings = settings
        self._analyze_function = analyze_function
        self._tasks: Dict[str, AnalysisTask] = {}
        self._tasks_lock = threading.RLock()
        self._slots = threading.BoundedSemaphore(1 + settings.max_pending_tasks)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="smoke-gpu-analysis")
        self._journal = TaskJournal(settings.results_root)
        self._started = False
        self._closed = False

    def start(self):
        with self._tasks_lock:
            if self._closed:
                raise RuntimeError("Analysis manager is closed")
            if self._started:
                return
            self._journal.acquire()
            try:
                for task_id in self._journal.ids():
                    record = self._journal.read(task_id)
                    if record is None:
                        continue
                    task = self._from_record(record)
                    if task.status in (PENDING, RUNNING):
                        task = replace(task, status=FAILED, summary=None,
                                       error_message="ANALYSIS_INTERRUPTED: service stopped; submit a new attempt")
                        self._persist(task)
                    elif task.status == COMPLETED:
                        try:
                            self._validate_artifacts(task.output_dir, task.summary)
                        except (OSError, ValueError, RuntimeError, TypeError, AttributeError, KeyError):
                            self._persist(replace(task, status=FAILED, summary=None,
                                                  error_message="ARTIFACTS_UNAVAILABLE_AFTER_RESTART"))
                self._started = True
            except Exception:
                self._journal.close()
                raise

    def submit(self, task_id, original_filename, input_path, output_dir, input_sha256=None) -> AnalysisTask:
        self.start()
        folder = self._journal.folder(task_id)
        if (Path(input_path).resolve() != folder / "input/original.mp4"
                or Path(output_dir).resolve() != folder / "output"):
            raise ValueError("Analysis paths must belong to the task directory")
        task = AnalysisTask(task_id, PENDING, original_filename, Path(input_path), Path(output_dir),
                            input_sha256=input_sha256)
        with self._tasks_lock:
            if self._closed:
                raise RuntimeError("Analysis manager is closed")
            if task_id in self._tasks or self._journal.read(task_id) is not None:
                raise ValueError("Task already exists")
            if not self._slots.acquire(blocking=False):
                raise TaskCapacityError("Analysis capacity reached; retry after an active task completes")
            try:
                self._persist(task)
                self._tasks[task_id] = task
                self._executor.submit(self._execute, task_id)
            except Exception:
                self._tasks.pop(task_id, None)
                self._slots.release()
                raise
        return copy.deepcopy(task)

    def get(self, task_id) -> Optional[AnalysisTask]:
        self.start()
        with self._tasks_lock:
            task = self._tasks.get(task_id)
            if task is not None:
                return copy.deepcopy(task)
            record = self._journal.read(task_id)
            return self._from_record(record) if record is not None else None

    def shutdown(self, wait=True):
        with self._tasks_lock:
            self._closed = True
        self._executor.shutdown(wait=wait, cancel_futures=False)
        if wait:
            self._journal.close()

    def _from_record(self, value):
        folder = self._journal.folder(value["task_id"])
        return AnalysisTask(value["task_id"], value["status"], value["original_filename"],
                            folder / "input/original.mp4", folder / "output",
                            value.get("error_message"), value.get("summary"), value.get("input_sha256"))

    def _persist(self, task):
        self._journal.write(dict(schema_version=1, task_id=task.task_id, status=task.status,
                                 original_filename=task.original_filename,
                                 error_message=task.error_message, summary=task.summary,
                                 input_sha256=task.input_sha256))

    def _update(self, task_id, **values):
        with self._tasks_lock:
            task = replace(self._tasks[task_id], **values)
            self._persist(task)
            self._tasks[task_id] = task

    def _execute(self, task_id):
        try:
            self._update(task_id, status=RUNNING)
            with self._tasks_lock:
                task = copy.deepcopy(self._tasks[task_id])
            summary = self._analyze_function(video_path=task.input_path, model_path=self.settings.model_path,
                                             output_dir=task.output_dir, device=self.settings.device,
                                             confidence=self.settings.confidence)
            self._validate_artifacts(task.output_dir, summary)
            self._update(task_id, status=COMPLETED, summary=summary, error_message=None)
        except Exception as exc:
            LOGGER.exception("Analysis task %s failed", task_id)
            message = str(exc).strip() or exc.__class__.__name__
            try:
                self._update(task_id, status=FAILED, error_message=message, summary=None)
            except (OSError, ValueError):
                LOGGER.exception("Could not persist failed task %s", task_id)
                with self._tasks_lock:
                    self._tasks[task_id] = replace(self._tasks[task_id], status=FAILED,
                                                   error_message="TASK_STATE_WRITE_FAILED", summary=None)
        finally:
            with self._tasks_lock:
                # Terminal records remain on disk; memory only retains active work.
                if self._tasks.get(task_id) and self._tasks[task_id].error_message != "TASK_STATE_WRITE_FAILED":
                    self._tasks.pop(task_id, None)
                self._slots.release()

    def _validate_artifacts(self, output_dir, summary):
        if not isinstance(summary, dict):
            raise ValueError("Completed task must have a summary")
        for name in ("annotated_video.mp4", "detection_results.json", "video_summary.json"):
            artifact = output_dir / name
            if not artifact.is_file() or artifact.stat().st_size <= 0:
                raise RuntimeError("Expected analysis artifact is missing or empty: " + name)
        summary_file = output_dir / "video_summary.json"
        if summary_file.stat().st_size > MAX_STATE_BYTES:
            raise ValueError("Summary exceeds size limit")
        if json.loads(summary_file.read_text(encoding="utf-8")) != summary:
            raise ValueError("Returned summary differs from the saved artifact")
        if summary.get("evidence_provenance") is not None:
            from app.evidence_contract import EvidenceProvenance
            provenance = EvidenceProvenance.model_validate(summary["evidence_provenance"])
            provenance.validate_totals(summary.get("frame_count"), summary.get("positive_frame_count"))
        for keyframe in summary.get("keyframes", []):
            relative_file = keyframe.get("file")
            if not relative_file:
                raise RuntimeError("Keyframe metadata is missing a file path")
            keyframe_path = (output_dir / relative_file).resolve()
            if (not keyframe_path.is_relative_to(output_dir.resolve()) or not keyframe_path.is_file()
                    or keyframe_path.stat().st_size <= 0):
                raise RuntimeError("Expected keyframe is missing or empty")
