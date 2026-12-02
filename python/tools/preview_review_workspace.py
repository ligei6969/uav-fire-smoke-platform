"""Loopback read-only synthetic UI preview. No business DB, real media or remote model."""

import argparse
import asyncio
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.models import AgentError, AnalyzeRequest
from app.fire_agent.orchestrator import IncidentAnalysisAgent
from tools.verify_fire_agent_provider import synthetic_snapshot

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web/springboot/uav-video-platform"
PREVIEW = WEB / "target/review-preview"
STATIC = WEB / "src/main/resources/static"


class FailedProvider:
    name, model = "synthetic", "fault-injection"

    async def generate_structured(self, context):
        raise AgentError("MODEL_UNAVAILABLE", "Synthetic model outage")


async def runs():
    reports = {}
    for case in ("1", "2", "3", "4"):
        snapshot = synthetic_snapshot("missing_location" if case == "2" else "complete")
        evidence = [item.model_copy(update=dict(id=str(10+i), videoEvidenceUrl=f"/videos/9?attempt=2&timeSec={item.videoTimeSec}"))
                    for i, item in enumerate(snapshot.evidence)]
        snapshot = snapshot.model_copy(update=dict(id=case, evidence=evidence))
        client = AsyncMock()
        client.read.return_value = snapshot
        request = AnalyzeRequest(run_id="8", analysis_task_id="2", snapshot_hash="a"*64, snapshot_version=1)
        trace = await IncidentAnalysisAgent(client, FailedProvider() if case == "4" else None).run(case, request)
        reports[case] = dict(id="8", caseId=case, createdAt="合成测试", status=trace["status"], trace=trace)
    return reports


def handler(reports):
    class PreviewHandler(BaseHTTPRequestHandler):
        def send(self, content, mime="application/json; charset=utf-8", status=200):
            data = content if isinstance(content, bytes) else content.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def payload(self, data):
            self.send(json.dumps(dict(success=True, data=data), ensure_ascii=False))

        def do_GET(self):
            path = urlsplit(self.path).path
            parts = path.strip("/").split("/")
            file = None
            if path in ("/", "/incidents"):
                file = PREVIEW / "index.html"
            elif len(parts) == 2 and parts[0] == "incidents" and parts[1] in reports:
                file = PREVIEW / f"case-{parts[1]}.html"
            elif len(parts) == 5 and parts[:2] == ["api", "fire-incidents"] and parts[2] in reports and parts[3:] == ["agent-runs", "8"]:
                return self.payload(reports[parts[2]])
            elif len(parts) == 4 and parts[:2] == ["api", "fire-incidents"] and parts[2] in reports:
                if parts[3] == "agent-runs":
                    return self.payload([reports[parts[2]]])
                if parts[3] == "reviews":
                    case = parts[2]
                    return self.payload(dict(status="FALSE_POSITIVE" if case == "3" else "PENDING_REVIEW",
                        latestReviewId="7" if case == "3" else None, history=[dict(id="7", previousReviewId=None,
                            status="FALSE_POSITIVE", reviewer="合成复核人", note="仅用于测试的误报结论",
                            createdAt="合成测试", simulation=True, falsePositiveReason="cloud")] if case == "3" else []))
            elif path.startswith(("/css/", "/js/")) and ".." not in parts:
                file = STATIC.joinpath(*parts)
            elif path == "/webjars/bootstrap/5.3.8/css/bootstrap.min.css":
                file = PREVIEW / "bootstrap.min.css"
            elif path == "/favicon.ico":
                return self.send(b"", status=204)
            else:
                return self.send('{"success":false,"message":"合成只读预览：此接口未接入，地图故障为预期场景。"}', status=503)
            if file is None or not file.is_file():
                return self.send('{"success":false,"message":"请先运行 ReviewWorkspaceTemplateTest。"}', status=404)
            mime = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}[file.suffix]
            content = file.read_bytes()
            if file.suffix == ".html":
                content = content.replace(b"<main ", '<p class="container mt-3">合成只读预览：未连接业务库，不能保存复核，不读取真实视频或调用模型。</p><main '.encode())
            self.send(content, mime)

        def do_POST(self):
            self.send('{"success":false,"message":"合成只读预览不保存记录；请使用 DOM 测试验证提交。"}', status=405)
    return PreviewHandler


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8099)
    args = parser.parse_args()
    if not (PREVIEW / "index.html").is_file():
        parser.error("Run the Java ReviewWorkspaceTemplateTest first")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(asyncio.run(runs())))
    print(f"Synthetic read-only preview: http://127.0.0.1:{server.server_port}/incidents", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
