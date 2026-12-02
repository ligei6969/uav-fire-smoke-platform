package com.uav.platform.controller;

import com.uav.platform.common.Result;
import com.uav.platform.service.FireAgentRunStore;
import com.uav.platform.service.FireAgentService;
import com.uav.platform.service.FireAgentStreamService;
import org.springframework.http.MediaType;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/fire-incidents/{caseId}/agent-runs")
public class FireAgentController {
    private final FireAgentService service;
    private final FireAgentStreamService streams;

    public FireAgentController(FireAgentService service, FireAgentStreamService streams) {
        this.service = service;
        this.streams = streams;
    }

    @GetMapping(value = "/{runId}/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public ResponseEntity<SseEmitter> stream(@PathVariable long caseId, @PathVariable long runId) {
        return ResponseEntity.ok().header("Cache-Control", "no-store")
                .header("X-Accel-Buffering", "no").body(streams.subscribe(caseId, runId));
    }

    @PostMapping
    public ResponseEntity<Result<FireAgentRunStore.Run>> start(@PathVariable long caseId) {
        return ResponseEntity.status(HttpStatus.ACCEPTED).body(Result.success(service.start(caseId)));
    }

    @GetMapping
    public Result<List<FireAgentRunStore.Run>> list(@PathVariable long caseId) {
        return Result.success(service.list(caseId));
    }

    @GetMapping("/{runId}")
    public Result<FireAgentRunStore.Run> get(@PathVariable long caseId, @PathVariable long runId) {
        return Result.success(service.get(caseId, runId));
    }
}
