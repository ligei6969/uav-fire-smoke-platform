package com.uav.platform.controller;

import com.uav.platform.dto.IncidentReviewRequest;
import com.uav.platform.exception.ApiExceptionHandler;
import com.uav.platform.exception.BusinessException;
import com.uav.platform.service.IncidentReviewService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import static org.hamcrest.Matchers.containsString;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class IncidentReviewControllerTest {
    private IncidentReviewService service;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        service = mock(IncidentReviewService.class);
        mvc = MockMvcBuilders.standaloneSetup(new IncidentReviewController(service))
                .setControllerAdvice(new ApiExceptionHandler()).build();
    }

    @Test
    void returnsConflictAsUnifiedJsonWhenReviewSnapshotIsStale() throws Exception {
        when(service.append(eq(42L), any(IncidentReviewRequest.class)))
                .thenThrow(new BusinessException(HttpStatus.CONFLICT, "事件快照已变化，请刷新后重试"));

        mvc.perform(post("/api/fire-incidents/42/reviews")
                        .header("X-Review-Intent", "human-review")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(request("测试人员")))
                .andExpect(status().isConflict())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.message").value("事件快照已变化，请刷新后重试"));

        verify(service).append(eq(42L), any(IncidentReviewRequest.class));
    }

    @Test
    void returnsBadRequestAsUnifiedJsonBeforeSavingInvalidReview() throws Exception {
        mvc.perform(post("/api/fire-incidents/42/reviews")
                        .header("X-Review-Intent", "human-review")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(request("")))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.success").value(false))
                .andExpect(jsonPath("$.message").value(containsString("reviewer")));

        verifyNoInteractions(service);
    }

    private String request(String reviewer) {
        return """
                {"snapshotHash":"%s","status":"CONFIRMED","reviewer":"%s",
                 "note":"已人工回看证据","humanConfirmed":true}
                """.formatted("a".repeat(64), reviewer);
    }
}
