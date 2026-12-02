"""Independent internal FastAPI service (port 8002)."""

import asyncio
import secrets
from collections import OrderedDict
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query

from .config import Settings
from .cache import AnalysisResultCache
from .models import AnalyzeRequest
from .orchestrator import IncidentAnalysisAgent
from .providers.anthropic_provider import AnthropicProvider
from .providers.mock_provider import MockModelProvider
from .tools.client import IncidentClient


def create_app(settings: Optional[Settings] = None, agent=None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Fire Incident Agent", version="0.9.0")
    app.state.settings = settings
    provider = {"rules": lambda: None, "mock": MockModelProvider,
                "anthropic": AnthropicProvider}.get(settings.provider)
    if provider is None:
        raise ValueError("Configured provider is not implemented yet")
    engine = agent or IncidentAnalysisAgent(IncidentClient(settings), provider(), settings.max_tool_calls,
                                           cache=AnalysisResultCache(ttl=settings.cache_ttl))
    runs = OrderedDict()
    active = set()

    def authorized(x_fire_agent_token: str = Header(default="")):
        if not settings.internal_token:
            raise HTTPException(503, "FIRE_AGENT_INTERNAL_TOKEN is not configured")
        if not secrets.compare_digest(x_fire_agent_token.encode(), settings.internal_token.encode()):
            raise HTTPException(401, "Invalid service token")

    @app.post("/internal/v1/incidents/{case_id}/analyze", dependencies=[Depends(authorized)])
    async def analyze(request: AnalyzeRequest, case_id: str = Path(pattern=r"^[1-9][0-9]{0,19}$")):
        identity = (case_id, request.snapshot_hash, request.analysis_task_id, request.snapshot_version)
        if request.run_id in runs:
            saved_identity, result = runs[request.run_id]
            if saved_identity != identity:
                raise HTTPException(409, "Run identity conflict")
            return result
        if request.run_id in active:
            raise HTTPException(409, "Run already in progress")
        if len(active) >= 2:
            raise HTTPException(503, "Agent capacity reached")
        active.add(request.run_id)
        try:
            result = await asyncio.wait_for(engine.run(case_id, request), timeout=60)
            runs[request.run_id] = (identity, result)
            while len(runs) > 128:
                runs.popitem(last=False)
            return result
        except asyncio.TimeoutError:
            raise HTTPException(504, "Agent run exceeded time budget")
        finally:
            active.discard(request.run_id)

    @app.get("/internal/v1/runs/{run_id}", dependencies=[Depends(authorized)])
    def read_run(run_id: str = Path(pattern=r"^[1-9][0-9]{0,19}$"),
                 case_id: str = Query(pattern=r"^[1-9][0-9]{0,19}$")):
        value = runs.get(run_id)
        if value is None or value[0][0] != case_id:
            raise HTTPException(404, "Run not retained; read durable history from Spring Boot")
        return value[1]

    @app.get("/health")
    def health():
        return {"status": "UP", "service": "fire-agent", "version": "0.9.0",
                "provider": settings.provider}

    return app


app = create_app()
