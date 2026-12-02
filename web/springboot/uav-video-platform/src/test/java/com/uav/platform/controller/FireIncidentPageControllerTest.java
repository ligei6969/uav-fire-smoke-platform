package com.uav.platform.controller;

import com.uav.platform.dto.FireIncidentSummaryResponse;
import com.uav.platform.exception.BusinessException;
import com.uav.platform.service.FireIncidentService;
import com.uav.platform.service.IncidentReviewService;
import org.junit.jupiter.api.Test;
import org.springframework.ui.ExtendedModelMap;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class FireIncidentPageControllerTest {
    private final FireIncidentService incidents = mock(FireIncidentService.class);
    private final IncidentReviewService reviews = mock(IncidentReviewService.class);
    private final FireIncidentPageController controller = new FireIncidentPageController(incidents, reviews);

    private FireIncidentSummaryResponse incident(long id) {
        var row = mock(FireIncidentSummaryResponse.class);
        when(row.id()).thenReturn(id);
        return row;
    }

    @Test
    void pendingIncludesUncertainButNotConfirmedOrFalsePositive() {
        var rows = List.of(incident(1), incident(2), incident(3), incident(4));
        when(incidents.list()).thenReturn(rows);
        when(reviews.latestStatuses()).thenReturn(Map.of(2L, "CONFIRMED", 3L, "FALSE_POSITIVE", 4L, "UNCERTAIN"));
        var model = new ExtendedModelMap();
        assertThat(controller.list("pending", model)).isEqualTo("incidents/list");
        assertThat(model.get("incidents")).isEqualTo(List.of(rows.get(0), rows.get(3)));
        assertThat(model.get("pendingCount")).isEqualTo(2);
        assertThat(model.get("totalCount")).isEqualTo(4);
        verify(reviews).latestStatuses();
        verifyNoMoreInteractions(reviews);
    }

    @Test
    void allRetainsCompletedHumanDecisionsAndEmptyQueueIsNotNoData() {
        var rows = List.of(incident(1));
        when(incidents.list()).thenReturn(rows);
        when(reviews.latestStatuses()).thenReturn(Map.of(1L, "FALSE_POSITIVE"));
        var model = new ExtendedModelMap();
        controller.list("pending", model);
        assertThat(model.get("incidents")).isEqualTo(List.of());
        assertThat(model.get("totalCount")).isEqualTo(1);
        controller.list("all", model);
        assertThat(model.get("incidents")).isEqualTo(rows);
        assertThat(model.get("view")).isEqualTo("all");
    }

    @Test
    void invalidViewDoesNotReadOrWriteBusinessData() {
        assertThatThrownBy(() -> controller.list("confirmed", new ExtendedModelMap()))
                .isInstanceOf(BusinessException.class);
        verifyNoInteractions(incidents, reviews);
    }
}
