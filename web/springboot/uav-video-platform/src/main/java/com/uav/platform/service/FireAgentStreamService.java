package com.uav.platform.service;

import com.uav.platform.exception.BusinessException;
import jakarta.annotation.PreDestroy;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executor;
import java.util.concurrent.Semaphore;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Supplier;

/** Case-scoped status snapshots, not model token streaming. Reconnect reads durable state. */
@Service
public class FireAgentStreamService {
    private final FireAgentService service;
    private final Supplier<SseEmitter> emitters;
    private final Executor executor;
    private final Semaphore capacity = new Semaphore(32);
    private final Map<SseEmitter, Runnable> active = new ConcurrentHashMap<>();

    @Autowired
    public FireAgentStreamService(FireAgentService service) {
        this(service, () -> new SseEmitter(95_000L), task -> Thread.startVirtualThread(task));
    }

    FireAgentStreamService(FireAgentService service, Supplier<SseEmitter> emitters, Executor executor) {
        this.service = service;
        this.emitters = emitters;
        this.executor = executor;
    }

    public SseEmitter subscribe(long caseId, long runId) {
        // Validate before committing an SSE response, including on reconnection.
        var initial = service.get(caseId, runId);
        if (!capacity.tryAcquire()) throw new BusinessException(HttpStatus.TOO_MANY_REQUESTS, "状态连接已满，请稍后重试");
        var emitter = emitters.get();
        var closed = new AtomicBoolean();
        Runnable release = () -> {
            if (closed.compareAndSet(false, true)) {
                active.remove(emitter);
                capacity.release();
            }
        };
        active.put(emitter, () -> { release.run(); emitter.complete(); });
        emitter.onCompletion(release);
        emitter.onTimeout(release);
        emitter.onError(error -> release.run());
        try {
            executor.execute(() -> {
                try {
                    var run = initial;
                    long deadline = System.nanoTime() + 90_000_000_000L;
                    while (!closed.get() && System.nanoTime() < deadline) {
                        emitter.send(SseEmitter.event().name("run").id(run.id() + ":" + run.status()).data(run));
                        if (!"PENDING".equals(run.status())) break;
                        Thread.sleep(1000);
                        if (closed.get()) break;
                        run = service.get(caseId, runId);
                    }
                    if (!closed.get()) emitter.complete();
                } catch (InterruptedException exception) {
                    Thread.currentThread().interrupt();
                    emitter.complete();
                } catch (Exception exception) {
                    // Never expose upstream exception text or credentials in stream events.
                    emitter.complete();
                } finally {
                    release.run();
                }
            });
        } catch (RuntimeException exception) {
            release.run();
            emitter.complete();
            throw new BusinessException(HttpStatus.SERVICE_UNAVAILABLE, "状态服务暂不可用");
        }
        return emitter;
    }

    @PreDestroy
    public void close() { active.values().forEach(Runnable::run); }
}
