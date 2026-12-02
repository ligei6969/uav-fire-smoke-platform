"""Single-agent execution with bounded tools, grounded output, and rule fallback."""

import asyncio
import time
from datetime import datetime, timezone

from pydantic import ValidationError

from .models import AgentError, ProviderResult
from .cache import AGENT_VERSION, AnalysisCacheKey
from .rules import PROMPT_VERSION, baseline, validate_grounding, compose_interpretation
from .tools.registry import ToolSession


class IncidentAnalysisAgent:
    def __init__(self, client, provider=None, max_calls=8, model_timeout=45.0, cache=None):
        self.client = client
        self.provider = provider
        self.max_calls = max_calls
        self.model_timeout = model_timeout
        self.cache = cache

    async def run(self, case_id, request):
        started = time.monotonic()
        trace = dict(run_id=request.run_id, case_id=case_id,
                     analysis_task_id=request.analysis_task_id, snapshot_version=request.snapshot_version,
                     snapshot_hash=request.snapshot_hash, agent_name="IncidentAnalysisAgent",
                     model_provider=self.provider.name if self.provider else "rules",
                     model_name=self.provider.model if self.provider else "deterministic-v1",
                     prompt_version=PROMPT_VERSION, agent_version=AGENT_VERSION,
                     cache_hit=False, cache_source_run_id=None, status="FAILED", degraded=False,
                     report_version="incident-report-v2", model_interpretation=None,
                     validation_result=dict(status="NOT_CALLED", error_code=None),
                     input_json=None, output_json=None, tool_calls=[], error_message=None,
                     input_tokens=None, output_tokens=None, created_at=datetime.now(timezone.utc).isoformat())
        session = None
        try:
            snapshot = await self.client.read(case_id, request.snapshot_hash,
                                              request.analysis_task_id, request.snapshot_version)
            session = ToolSession(snapshot, max_calls=self.max_calls)
            arguments = {"case_id": case_id}
            context = {field: session.call(tool, arguments) for field, tool in (
                ("summary", "get_incident_summary"), ("evidence", "get_detection_evidence"),
                ("timeline", "get_detection_timeline"), ("location", "get_target_geolocation"),
                ("telemetry", "get_telemetry_snapshot"), ("waypoints", "get_recheck_waypoints"))}
            trace["input_json"] = context
            output = baseline(context)
            key = AnalysisCacheKey.build(case_id, request, context, trace["model_provider"],
                                         trace["model_name"], PROMPT_VERSION)
            cached = self.cache.get(key) if self.cache else None
            if cached:
                validate_grounding(cached[0], context)
                output = cached[0]
                trace.update(cache_hit=True, cache_source_run_id=cached[1], input_tokens=0, output_tokens=0)
                trace["validation_result"] = dict(status="REUSED", error_code=None)
            if not cached and self.provider and context["evidence"]:
                try:
                    generated = await asyncio.wait_for(
                        self.provider.generate_structured(context), self.model_timeout)
                    generated = ProviderResult.model_validate(generated)
                    trace.update(input_tokens=generated.input_tokens, output_tokens=generated.output_tokens)
                    if generated.interpretation is not None:
                        trace["model_interpretation"] = generated.interpretation.model_dump()
                        output = compose_interpretation(generated.interpretation, context)
                    else:
                        validate_grounding(generated.output, context)
                        output = generated.output
                    trace["validation_result"] = dict(status="ACCEPTED", error_code=None)
                except asyncio.TimeoutError:
                    trace.update(degraded=True, error_message="MODEL_TIMEOUT")
                except AgentError as exc:
                    trace.update(degraded=True, error_message=exc.code)
                except ValidationError:
                    trace.update(degraded=True, error_message="STRUCTURED_OUTPUT_INVALID")
                except Exception:
                    # Never persist arbitrary provider messages (headers/keys may be present).
                    trace.update(degraded=True, error_message="MODEL_UNAVAILABLE")
            if trace["degraded"]:
                trace["validation_result"] = dict(
                    status="NO_MODEL_OUTPUT" if trace["error_message"] in ("MODEL_TIMEOUT", "MODEL_UNAVAILABLE") else "REJECTED",
                    error_code=trace["error_message"])
                output.safety_notes.append("模型分析失败，已降级为规则基础报告。")
            trace.update(output_json=output.model_dump(),
                         status="PARTIAL_COMPLETED" if trace["degraded"] or output.missing_data else "COMPLETED")
            if self.cache and not cached and not trace["degraded"]:
                self.cache.put(key, output, request.run_id)
        except AgentError as exc:
            trace["error_message"] = exc.code
        finally:
            trace["tool_calls"] = session.calls if session else []
            trace["latency_ms"] = int((time.monotonic() - started) * 1000)
            trace["completed_at"] = datetime.now(timezone.utc).isoformat()
        return trace
