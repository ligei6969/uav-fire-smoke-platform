"""Bounded process-local cache; authorization and snapshot validation precede lookup."""

import hashlib
import json
import math
import time
from collections import OrderedDict
from dataclasses import dataclass

from .models import IncidentAnalysisResult

AGENT_VERSION = "incident-agent-v0.9.5"


@dataclass(frozen=True)
class AnalysisCacheKey:
    case_id: str
    analysis_task_id: str
    snapshot_hash: str
    snapshot_version: int
    agent_version: str
    prompt_version: str
    provider: str
    model: str
    context_hash: str

    @classmethod
    def build(cls, case_id, request, context, provider, model, prompt_version):
        payload = json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return cls(case_id, request.analysis_task_id, request.snapshot_hash, request.snapshot_version,
                   AGENT_VERSION, prompt_version, provider, model, hashlib.sha256(payload.encode()).hexdigest())


class AnalysisResultCache:
    def __init__(self, ttl=600.0, max_entries=128, max_bytes=8_000_000, clock=time.monotonic):
        if not math.isfinite(ttl) or ttl < 0 or max_entries < 1 or max_bytes < 1:
            raise ValueError("Invalid cache limits")
        self.ttl, self.max_entries, self.max_bytes = ttl, max_entries, max_bytes
        self.clock = clock
        self.entries = OrderedDict()
        self.size = 0

    def _remove(self, key):
        value = self.entries.pop(key)
        self.size -= len(value[1])

    def _expire(self):
        now = self.clock()
        for key, value in list(self.entries.items()):
            if value[0] <= now:
                self._remove(key)

    def get(self, key):
        self._expire()
        value = self.entries.get(key)
        if value is None:
            return None
        self.entries.move_to_end(key)
        # Reconstruct, never share a mutable output object across runs.
        return IncidentAnalysisResult.model_validate_json(value[1]), value[2]

    def put(self, key, output, run_id):
        self._expire()
        data = output.model_dump_json().encode()
        if not self.ttl or len(data) > min(200_000, self.max_bytes):
            return
        if key in self.entries:
            self._remove(key)
        self.entries[key] = (self.clock() + self.ttl, data, run_id)
        self.size += len(data)
        while len(self.entries) > self.max_entries or self.size > self.max_bytes:
            self._remove(next(iter(self.entries)))
