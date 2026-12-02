package com.uav.platform.controller;

import com.uav.platform.dto.FireIncidentCreateRequest;
import com.uav.platform.dto.FireIncidentResponse;
import com.uav.platform.service.FireIncidentService;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class FireIncidentApiControllerTest {

    @Test
    void exposesCreateAndReadOnlyIncidentEndpoints() {
        FireIncidentService service = mock(FireIncidentService.class);
        FireIncidentCreateRequest request = new FireIncidentCreateRequest(42L, 88L);
        FireIncidentResponse incident = response();
        when(service.create(request)).thenReturn(incident);
        when(service.get(900L)).thenReturn(incident);
        when(service.list()).thenReturn(List.of());
        when(service.getEvidence(900L)).thenReturn(List.of());
        when(service.getLocation(900L)).thenReturn(null);
        when(service.getWaypoints(900L)).thenReturn(List.of());
        FireIncidentApiController controller = new FireIncidentApiController(service);

        assertThat(controller.create(request).getStatusCode())
                .isEqualTo(HttpStatus.CREATED);
        assertThat(controller.create(request).getBody().data()).isSameAs(incident);
        assertThat(controller.detail(900L).data()).isSameAs(incident);
        assertThat(controller.list().data()).isEmpty();
        assertThat(controller.evidence(900L).data()).isEmpty();
        assertThat(controller.location(900L).data()).isNull();
        assertThat(controller.waypoints(900L).data()).isEmpty();
    }

    private FireIncidentResponse response() {
        LocalDateTime now = LocalDateTime.of(2026, 8, 29, 10, 0);
        return new FireIncidentResponse(
                900L, 42L, 88L, "测试视频", "flight.mp4", "READY", true,
                10.0, 100, 10.0, 5, 0.05, 1.0, 3.0, 0.9, 0.8,
                true, List.of(), 1, "a".repeat(64), now, now, now,
                List.of(), null, List.of(), null);
    }
}
