package com.uav.platform.service;

import com.uav.platform.exception.BusinessException;
import org.junit.jupiter.api.Test;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.ArrayList;
import java.util.concurrent.Executor;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class FireAgentStreamServiceTest {
    private final FireAgentService service = mock(FireAgentService.class);

    private FireAgentRunStore.Run run(String status) {
        return new FireAgentRunStore.Run("3", "2", "1", 1, "a".repeat(64), status, null, "now", null);
    }

    @Test
    void terminalStateSentOnceAndConnectionReleased() throws Exception {
        when(service.get(2, 3)).thenReturn(run("COMPLETED"));
        var emitter = mock(SseEmitter.class);
        var streams = new FireAgentStreamService(service, () -> emitter, Runnable::run);
        for (int i = 0; i < 40; i++) streams.subscribe(2, 3);
        verify(emitter, times(40)).send(any(SseEmitter.SseEventBuilder.class));
        verify(emitter, times(40)).complete();
    }

    @Test
    void pendingTransitionsToTerminal() throws Exception {
        when(service.get(2, 3)).thenReturn(run("PENDING"), run("PARTIAL_COMPLETED"));
        var emitter = mock(SseEmitter.class);
        var streams = new FireAgentStreamService(service, () -> emitter, Runnable::run);
        streams.subscribe(2, 3);
        verify(emitter, times(2)).send(any(SseEmitter.SseEventBuilder.class));
        verify(emitter).complete();
    }

    @Test
    void invalidCaseRejectedBeforeAllocation() {
        when(service.get(9, 3)).thenThrow(new BusinessException("分析运行不存在"));
        var executor = mock(Executor.class);
        var streams = new FireAgentStreamService(service, SseEmitter::new, executor);
        assertThatThrownBy(() -> streams.subscribe(9, 3)).isInstanceOf(BusinessException.class);
        verifyNoInteractions(executor);
    }

    @Test
    void capacityBoundedAndDisconnectReleasesSlot() {
        when(service.get(2, 3)).thenReturn(run("PENDING"));
        var callbacks = new ArrayList<Runnable>();
        var streams = new FireAgentStreamService(service, () -> {
            var emitter = mock(SseEmitter.class);
            doAnswer(call -> { callbacks.add(call.getArgument(0)); return null; }).when(emitter).onCompletion(any());
            return emitter;
        }, task -> {});
        for (int i = 0; i < 32; i++) streams.subscribe(2, 3);
        assertThatThrownBy(() -> streams.subscribe(2, 3)).isInstanceOf(BusinessException.class);
        callbacks.getFirst().run();
        callbacks.getFirst().run(); // Double callbacks must not inflate capacity.
        streams.subscribe(2, 3);
        assertThatThrownBy(() -> streams.subscribe(2, 3)).isInstanceOf(BusinessException.class);
        streams.close();
    }

    @Test
    void sendFailureCompletesAndDoesNotLeakCapacity() throws Exception {
        when(service.get(2, 3)).thenReturn(run("PENDING"));
        var emitter = mock(SseEmitter.class);
        doThrow(new java.io.IOException("disconnected")).when(emitter).send(any(SseEmitter.SseEventBuilder.class));
        var streams = new FireAgentStreamService(service, () -> emitter, Runnable::run);
        for (int i = 0; i < 40; i++) streams.subscribe(2, 3);
        verify(emitter, times(40)).complete();
    }
}
