import json
import multiprocessing
import sys
import tempfile
import threading
import time
import unittest
import uuid
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.api import create_app
from ai_service.api import task_id_for_attempt, _adopt_upload
from ai_service.api_config import ApiSettings
from ai_service.task_manager import AnalysisTaskManager
from test_analysis_api import write_success_artifacts

ROOT = Path(__file__).resolve().parents[2] / "results/test_api_tmp"


def interrupted_worker(settings, task_id, started):
    def analyzer(**kwargs):
        started.set()
        threading.Event().wait(30)
        return write_success_artifacts(kwargs["output_dir"])
    manager = AnalysisTaskManager(settings, analyzer)
    task_root = settings.results_root / task_id
    manager.submit(task_id, "synthetic.mp4", task_root / "input/original.mp4", task_root / "output")
    threading.Event().wait(30)


class AnalysisRecoveryTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=str(ROOT))
        root = Path(self.temp.name)
        self.settings = ApiSettings(root, root / "model.pt", root / "tasks")

    def tearDown(self):
        self.temp.cleanup()

    def upload(self, client, expected=202):
        response = client.post("/api/v1/analysis-tasks", files={"video": ("synthetic.mp4", b"synthetic", "video/mp4")})
        self.assertEqual(response.status_code, expected, response.text)
        return response

    def terminal(self, client, task_id):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            response = client.get("/api/v1/analysis-tasks/" + task_id)
            if response.status_code == 200 and response.json()["status"] in ("COMPLETED", "FAILED"):
                return response.json()
            time.sleep(0.01)
        self.fail("Task did not reach terminal state")

    def test_completed_result_and_range_survive_service_restart(self):
        def analyzer(**kwargs):
            return write_success_artifacts(kwargs["output_dir"])
        with TestClient(create_app(self.settings, analyzer)) as client:
            created = self.upload(client)
            self.assertEqual(created.status_code, 202, created.text)
            task_id = created.json()["taskId"]
            self.assertEqual(self.terminal(client, task_id)["status"], "COMPLETED")
            original = client.get("/api/v1/analysis-tasks/" + task_id + "/result").json()
        with TestClient(create_app(self.settings, analyzer)) as client:
            self.assertEqual(client.get("/api/v1/analysis-tasks/" + task_id + "/result").json(), original)
            ranged = client.get("/api/v1/analysis-tasks/" + task_id + "/artifacts/annotated_video.mp4",
                                headers={"Range": "bytes=0-3"})
            self.assertEqual(ranged.status_code, 206)
            self.assertEqual(ranged.content, b"mock")

    def test_capacity_rejection_cleans_up_upload_and_recovers_after_completion(self):
        started, release = threading.Event(), threading.Event()
        settings = replace(self.settings, max_pending_tasks=0)
        def analyzer(**kwargs):
            started.set()
            release.wait(3)
            return write_success_artifacts(kwargs["output_dir"])
        with TestClient(create_app(settings, analyzer)) as client:
            try:
                first = self.upload(client).json()["taskId"]
                self.assertTrue(started.wait(2))
                rejected = self.upload(client, expected=429)
                self.assertEqual(rejected.status_code, 429)
                self.assertEqual(len(list(settings.results_root.glob("*/input"))), 1)
            finally:
                release.set()
            self.assertEqual(self.terminal(client, first)["status"], "COMPLETED")
            second = self.upload(client)
            self.assertEqual(second.status_code, 202)
            self.assertEqual(self.terminal(client, second.json()["taskId"])["status"], "COMPLETED")

    def test_corrupt_manifest_is_failed_not_silently_rerun(self):
        task_id = str(uuid.uuid4())
        folder = self.settings.results_root / task_id
        folder.mkdir(parents=True)
        (folder / "task.json").write_text("{broken", encoding="utf-8")
        def forbidden(**kwargs):
            self.fail("Recovery must never launch inference")
        with TestClient(create_app(self.settings, forbidden)) as client:
            result = client.get("/api/v1/analysis-tasks/" + task_id)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["status"], "FAILED")
            self.assertIn("TASK_STATE_CORRUPT", result.json()["errorMessage"])

    def test_process_kill_recovers_pending_and_running_as_failed(self):
        task_id = str(uuid.uuid4())
        folder = self.settings.results_root / task_id
        (folder / "input").mkdir(parents=True)
        (folder / "input/original.mp4").write_bytes(b"synthetic")
        (folder / "output").mkdir()
        context = multiprocessing.get_context("spawn")
        started = context.Event()
        process = context.Process(target=interrupted_worker, args=(self.settings, task_id, started))
        process.start()
        try:
            self.assertTrue(started.wait(8), "Child inference did not start")
        finally:
            process.terminate()
            process.join(10)
            if process.is_alive():
                process.kill()
                process.join(5)
        def forbidden(**kwargs):
            self.fail("Interrupted tasks need an explicit new attempt")
        with TestClient(create_app(self.settings, forbidden)) as client:
            result = client.get("/api/v1/analysis-tasks/" + task_id)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["status"], "FAILED")
            self.assertIn("ANALYSIS_INTERRUPTED", result.json()["errorMessage"])

    def test_second_owner_cannot_recover_another_live_services_tasks(self):
        manager = AnalysisTaskManager(self.settings, lambda **kwargs: {})
        other = AnalysisTaskManager(self.settings, lambda **kwargs: {})
        try:
            manager.start()
            with self.assertRaisesRegex(RuntimeError, "owned"):
                other.start()
        finally:
            manager.shutdown()
            other.shutdown()

    def test_saved_pending_task_is_not_automatically_dispatched(self):
        task_id = str(uuid.uuid4())
        folder = self.settings.results_root / task_id
        folder.mkdir(parents=True)
        (folder / "task.json").write_text(json.dumps(dict(
            schema_version=1, task_id=task_id, status="PENDING", original_filename="synthetic.mp4",
            summary=None, error_message=None)), encoding="utf-8")
        with TestClient(create_app(self.settings, lambda **kwargs: self.fail("Unexpected dispatch"))) as client:
            result = client.get("/api/v1/analysis-tasks/" + task_id).json()
            self.assertEqual(result["status"], "FAILED")
            self.assertIn("ANALYSIS_INTERRUPTED", result["errorMessage"])

    def test_incomplete_artifacts_cannot_be_recovered_as_completed(self):
        def analyzer(**kwargs):
            return write_success_artifacts(kwargs["output_dir"])
        with TestClient(create_app(self.settings, analyzer)) as client:
            task_id = self.upload(client).json()["taskId"]
            self.assertEqual(self.terminal(client, task_id)["status"], "COMPLETED")
        # Only remove this test's generated mock artifact.
        (self.settings.results_root / task_id / "output/annotated_video.mp4").unlink()
        with TestClient(create_app(self.settings, analyzer)) as client:
            result = client.get("/api/v1/analysis-tasks/" + task_id).json()
            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["errorMessage"], "ARTIFACTS_UNAVAILABLE_AFTER_RESTART")

    def test_invalid_capacity_is_rejected(self):
        for value in (-1, 33, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                replace(self.settings, max_pending_tasks=value)

    def test_repeated_submission_returns_original_task_without_second_inference(self):
        calls = []
        def analyzer(**kwargs):
            calls.append(1)
            return write_success_artifacts(kwargs["output_dir"])
        options = dict(headers={"X-Analysis-Attempt": "88"},
                       files={"video": ("synthetic.mp4", b"same-input", "video/mp4")})
        with TestClient(create_app(self.settings, analyzer)) as client:
            original = client.post("/api/v1/analysis-tasks", **options).json()["taskId"]
            self.assertEqual(self.terminal(client, original)["status"], "COMPLETED")
        # A lost response can be retried even after restarting the API process.
        with TestClient(create_app(self.settings, analyzer)) as client:
            repeated = client.post("/api/v1/analysis-tasks", **options)
            self.assertEqual(repeated.status_code, 202)
            self.assertEqual(repeated.json()["taskId"], original)
        self.assertEqual(len(calls), 1)

    def test_same_key_with_different_input_conflicts_without_overwriting(self):
        def analyzer(**kwargs):
            return write_success_artifacts(kwargs["output_dir"])
        with TestClient(create_app(self.settings, analyzer)) as client:
            response = client.post("/api/v1/analysis-tasks", headers={"X-Analysis-Attempt": "99"},
                                   files={"video": ("synthetic.mp4", b"original", "video/mp4")})
            task_id = response.json()["taskId"]
            self.terminal(client, task_id)
            conflict = client.post("/api/v1/analysis-tasks", headers={"X-Analysis-Attempt": "99"},
                                   files={"video": ("synthetic.mp4", b"different", "video/mp4")})
            self.assertEqual(conflict.status_code, 409)
            self.assertEqual((self.settings.results_root / task_id / "input/original.mp4").read_bytes(), b"original")
            self.assertEqual(self.terminal(client, task_id)["status"], "COMPLETED")

    def test_invalid_idempotency_header_is_rejected(self):
        with TestClient(create_app(self.settings, lambda **kwargs: {})) as client:
            response = client.post("/api/v1/analysis-tasks", headers={"X-Analysis-Attempt": "../bad"},
                                   files={"video": ("synthetic.mp4", b"input", "video/mp4")})
            self.assertEqual(response.status_code, 422)

    def test_remote_task_id_matches_java_contract(self):
        self.assertEqual(task_id_for_attempt("88"), "2b169faa-f7ce-387f-bf8b-69bb194d7f3a")

    def test_concurrent_repeated_uploads_create_one_task(self):
        from concurrent.futures import ThreadPoolExecutor
        release = threading.Event()
        calls = []
        def analyzer(**kwargs):
            calls.append(1)
            release.wait(3)
            return write_success_artifacts(kwargs["output_dir"])
        with TestClient(create_app(self.settings, analyzer)) as client:
            try:
                def post():
                    return client.post("/api/v1/analysis-tasks", headers={"X-Analysis-Attempt": "100"},
                                       files={"video": ("synthetic.mp4", b"same-input", "video/mp4")})
                with ThreadPoolExecutor(max_workers=2) as executor:
                    responses = list(executor.map(lambda _: post(), range(2)))
                self.assertEqual([r.status_code for r in responses], [202, 202])
                self.assertEqual(responses[0].json()["taskId"], responses[1].json()["taskId"])
            finally:
                release.set()
            self.terminal(client, responses[0].json()["taskId"])
        self.assertEqual(len(calls), 1)

    def test_transient_windows_directory_lock_is_retried(self):
        original = Path.rename
        calls = []
        def temporary_lock(path, target):
            calls.append(1)
            if len(calls) < 3:
                error = PermissionError("Temporary Windows directory lock")
                error.winerror = 5
                raise error
            return original(path, target)
        def analyzer(**kwargs):
            return write_success_artifacts(kwargs["output_dir"])
        with TestClient(create_app(self.settings, analyzer)) as client:
            with patch.object(Path, "rename", new=temporary_lock):
                task_id = self.upload(client).json()["taskId"]
            self.assertEqual(self.terminal(client, task_id)["status"], "COMPLETED")
        self.assertEqual(len(calls), 3)

    def test_permanent_directory_lock_stops_after_bounded_retries(self):
        error = PermissionError("Persistent lock")
        error.winerror = 32
        with patch.object(Path, "rename", side_effect=error) as rename, patch("ai_service.api.time.sleep"):
            with self.assertRaises(PermissionError):
                _adopt_upload(self.settings.results_root / "staging", self.settings.results_root / "target")
        self.assertEqual(rename.call_count, 5)
