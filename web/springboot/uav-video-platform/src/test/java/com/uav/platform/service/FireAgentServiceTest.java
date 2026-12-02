package com.uav.platform.service;

import com.uav.platform.exception.BusinessException;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class FireAgentServiceTest {
    @Test
    void disabledOrMissingTokenCannotCreateRun() {
        var incidents = mock(FireIncidentService.class);
        var store = mock(FireAgentRunStore.class);
        for (boolean enabled : new boolean[]{false, true}) {
            var service = new FireAgentService(incidents, store, JsonMapper.builder().build(), "http://127.0.0.1:8002", "", enabled);
            try {
                assertThatThrownBy(() -> service.start(1L)).isInstanceOf(BusinessException.class);
                verifyNoInteractions(incidents, store);
            } finally { service.close(); }
        }
    }

    @Test
    void readsRemainScopedToRequestedCase() {
        var incidents = mock(FireIncidentService.class);
        var store = mock(FireAgentRunStore.class);
        var service = new FireAgentService(incidents, store, JsonMapper.builder().build(), "http://127.0.0.1:8002", "token", true);
        try {
            service.get(12L, 34L);
            verify(incidents).get(12L);
            verify(store).get(12L, 34L);
            service.recover();
            verify(store).recoverInterrupted();
        } finally { service.close(); }
    }
}
