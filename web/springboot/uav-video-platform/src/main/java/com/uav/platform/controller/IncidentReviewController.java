package com.uav.platform.controller;

import com.uav.platform.common.Result;
import com.uav.platform.dto.IncidentReviewRequest;
import com.uav.platform.service.IncidentReviewService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

/** No Agent tool exposes this human-only write endpoint. */
@RestController
@RequestMapping("/api/fire-incidents/{caseId}/reviews")
public class IncidentReviewController {
    private final IncidentReviewService service;
    public IncidentReviewController(IncidentReviewService service) { this.service = service; }

    @GetMapping
    public Result<IncidentReviewService.ReviewState> get(@PathVariable long caseId) {
        return Result.success(service.get(caseId));
    }

    @PostMapping(consumes = "application/json", headers = "X-Review-Intent=human-review")
    @ResponseStatus(HttpStatus.CREATED)
    public Result<IncidentReviewService.ReviewState> append(
            @PathVariable long caseId, @Valid @RequestBody IncidentReviewRequest request) {
        return Result.success("人工复核已记录；原始事实未修改", service.append(caseId, request));
    }
}
