package com.uav.platform.service;

import com.uav.platform.exception.BusinessException;
import jakarta.annotation.PreDestroy;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import tools.jackson.databind.ObjectMapper;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Browser-facing coordinator; Python only consumes frozen incident APIs. */
@Service
public class FireAgentService {
    private final FireIncidentService incidents;
    private final FireAgentRunStore store;
    private final ObjectMapper json;
    private final String baseUrl;
    private final String token;
    private final boolean enabled;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
    private final ThreadPoolExecutor workers = new ThreadPoolExecutor(2, 2, 0, TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(8), r -> { var t = new Thread(r, "fire-agent-worker"); t.setDaemon(true); return t; });

    public FireAgentService(FireIncidentService incidents, FireAgentRunStore store, ObjectMapper json,
                            @Value("${FIRE_AGENT_URL:http://127.0.0.1:8002}") String baseUrl,
                            @Value("${FIRE_AGENT_INTERNAL_TOKEN:}") String token,
                            @Value("${FIRE_AGENT_ENABLED:false}") boolean enabled) {
        this.incidents = incidents;
        this.store = store;
        this.json = json;
        this.baseUrl = baseUrl.replaceAll("/+$", "");
        this.token = token;
        this.enabled = enabled;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void recover() {
        if (enabled) store.recoverInterrupted();
    }

    public FireAgentRunStore.Run start(long caseId) {
        if (!enabled || token.isBlank()) {
            throw new BusinessException(HttpStatus.SERVICE_UNAVAILABLE, "请使用 -EnableFireAgent 启动智能分析服务");
        }
        var incident = incidents.get(caseId);
        long runId = store.create(incident);
        try {
            workers.execute(() -> execute(caseId, runId, incident.analysisTaskId(), incident.snapshotHash(), incident.snapshotVersion()));
        } catch (RejectedExecutionException exception) {
            store.fail(caseId, runId, "RUN_CAPACITY_REACHED");
            throw new BusinessException(HttpStatus.TOO_MANY_REQUESTS, "分析任务已满，请稍后重试");
        }
        return store.get(caseId, runId);
    }

    private void execute(long caseId, long runId, long analysisTaskId, String hash, int version) {
        try {
            var body = Map.of("run_id", Long.toString(runId), "analysis_task_id", Long.toString(analysisTaskId),
                    "snapshot_hash", hash, "snapshot_version", version);
            var request = HttpRequest.newBuilder(URI.create(baseUrl + "/internal/v1/incidents/" + caseId + "/analyze"))
                    .timeout(Duration.ofSeconds(70)).header("Content-Type", "application/json")
                    .header("x-fire-agent-token", token).POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build();
            var response = readResponse(http, request, Duration.ofSeconds(70));
            if (response.statusCode() != 200) {
                store.fail(caseId, runId, "AGENT_SERVICE_UNAVAILABLE");
                return;
            }
            store.complete(caseId, runId, json.readTree(response.body()));
        } catch (TimeoutException exception) {
            store.fail(caseId, runId, "AGENT_SERVICE_TIMEOUT");
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            store.fail(caseId, runId, "RUN_INTERRUPTED");
        } catch (Exception exception) {
            store.fail(caseId, runId, "AGENT_EXECUTION_FAILED");
        }
    }

    static HttpResponse<byte[]> readResponse(HttpClient client, HttpRequest request, Duration budget)
            throws InterruptedException, ExecutionException, TimeoutException {
        var response = client.sendAsync(request,
                HttpResponse.BodyHandlers.limiting(HttpResponse.BodyHandlers.ofByteArray(), 2_000_000));
        try {
            // Includes the full bounded body, not only the response headers.
            return response.get(budget.toMillis(), TimeUnit.MILLISECONDS);
        } finally {
            if (!response.isDone()) response.cancel(true);
        }
    }

    public List<FireAgentRunStore.Run> list(long caseId) {
        incidents.get(caseId);
        return store.list(caseId);
    }

    public FireAgentRunStore.Run get(long caseId, long runId) {
        incidents.get(caseId);
        return store.get(caseId, runId);
    }

    @PreDestroy
    public void close() { workers.shutdownNow(); }
}
