package com.uav.platform.controller;

import com.uav.platform.common.Result;
import com.uav.platform.dto.FireIncidentCreateRequest;
import com.uav.platform.dto.FireIncidentEvidenceResponse;
import com.uav.platform.dto.FireIncidentLocationResponse;
import com.uav.platform.dto.FireIncidentResponse;
import com.uav.platform.dto.FireIncidentSummaryResponse;
import com.uav.platform.dto.FireIncidentWaypointResponse;
import com.uav.platform.service.FireIncidentService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** 火情事件快照的创建与只读查询 API。 */
@RestController
@RequestMapping("/api/fire-incidents")
public class FireIncidentApiController {

    private final FireIncidentService incidentService;

    public FireIncidentApiController(FireIncidentService incidentService) {
        this.incidentService = incidentService;
    }

    @PostMapping
    public ResponseEntity<Result<FireIncidentResponse>> create(
            @Valid @RequestBody FireIncidentCreateRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(Result.success("火情事件快照已冻结", incidentService.create(request)));
    }

    @GetMapping
    public Result<List<FireIncidentSummaryResponse>> list() {
        return Result.success(incidentService.list());
    }

    @GetMapping("/{caseId}")
    public Result<FireIncidentResponse> detail(@PathVariable Long caseId) {
        return Result.success(incidentService.get(caseId));
    }

    @GetMapping("/{caseId}/evidence")
    public Result<List<FireIncidentEvidenceResponse>> evidence(
            @PathVariable Long caseId) {
        return Result.success(incidentService.getEvidence(caseId));
    }

    @GetMapping("/{caseId}/location")
    public Result<FireIncidentLocationResponse> location(
            @PathVariable Long caseId) {
        return Result.success(incidentService.getLocation(caseId));
    }

    @GetMapping("/{caseId}/waypoints")
    public Result<List<FireIncidentWaypointResponse>> waypoints(
            @PathVariable Long caseId) {
        return Result.success(incidentService.getWaypoints(caseId));
    }
}
