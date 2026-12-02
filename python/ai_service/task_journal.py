"""Atomic per-task state and exclusive ownership for the existing single-process worker."""

import json
import os
import uuid
from pathlib import Path

MAX_STATE_BYTES = 8_000_000


class TaskJournal:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.owner = None

    def acquire(self):
        self.root.mkdir(parents=True, exist_ok=True)
        owner = (self.root / ".analysis-owner.lock").open("a+b")
        try:
            if owner.seek(0, 2) == 0:
                owner.write(b"0")
                owner.flush()
            owner.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(owner.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(owner.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.owner = owner
        except OSError as exc:
            owner.close()
            raise RuntimeError("Analysis results directory is already owned by another service") from exc

    def close(self):
        if self.owner is not None:
            self.owner.close()  # The OS releases the process-owned advisory lock.
            self.owner = None

    def folder(self, task_id):
        if str(uuid.UUID(task_id)) != task_id:
            raise ValueError("Task ID must be a canonical UUID")
        folder = (self.root / task_id).resolve()
        if not folder.is_relative_to(self.root):
            raise ValueError("Task path is outside the results directory")
        return folder

    def ids(self):
        for path in self.root.glob("*/task.json"):
            try:
                self.folder(path.parent.name)
            except ValueError:
                continue
            yield path.parent.name

    def read(self, task_id):
        try:
            path = self.folder(task_id) / "task.json"
        except (ValueError, AttributeError, TypeError):
            return None
        if not path.is_file():
            return None
        try:
            if path.stat().st_size > MAX_STATE_BYTES:
                raise ValueError("Task state exceeds size limit")
            value = json.loads(path.read_text(encoding="utf-8"))
            if (value.get("schema_version") != 1 or value.get("task_id") != task_id
                    or value.get("status") not in ("PENDING", "RUNNING", "COMPLETED", "FAILED")
                    or not isinstance(value.get("original_filename"), str)
                    or (value.get("status") == "COMPLETED" and not isinstance(value.get("summary"), dict))):
                raise ValueError("Invalid task state")
            return value
        except (OSError, ValueError, TypeError, AttributeError):
            return dict(schema_version=1, task_id=task_id, status="FAILED",
                        original_filename="unknown.mp4", error_message="TASK_STATE_CORRUPT", summary=None)

    def write(self, value):
        folder = self.folder(value["task_id"])
        folder.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(encoded) > MAX_STATE_BYTES:
            raise ValueError("Task state exceeds size limit")
        temporary = folder / "task.json.tmp"
        with temporary.open("wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, folder / "task.json")
