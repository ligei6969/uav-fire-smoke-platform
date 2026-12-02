package com.uav.platform.dto;

import com.uav.platform.entity.FireIncidentCase;
import tools.jackson.databind.annotation.JsonSerialize;
import tools.jackson.databind.ser.std.ToStringSerializer;

import java.time.LocalDateTime;
import java.util.List;

/** 火情事件列表项。 */
public record FireIncidentSummaryResponse(
        @JsonSerialize(using = ToStringSerializer.class) Long id,
        @JsonSerialize(using = ToStringSerializer.class) Long videoId,
        @JsonSerialize(using = ToStringSerializer.class) Long analysisTaskId,
        String videoTitle,
        String originalFilename,
        String status,
        Boolean smokeDetected,
        boolean simulation,
        List<String> missingDataCodes,
        int snapshotVersion,
        String snapshotHash,
        LocalDateTime sourceCompletedAt,
        LocalDateTime createdAt,
        LocalDateTime frozenAt) {

    public static FireIncidentSummaryResponse from(
            FireIncidentCase incident,
            List<String> missingDataCodes) {
        return new FireIncidentSummaryResponse(
                incident.getId(), incident.getVideoId(), incident.getAnalysisTaskId(),
                incident.getVideoTitle(), incident.getOriginalFilename(), incident.getStatus(),
                incident.getSmokeDetected(), Boolean.TRUE.equals(incident.getSimulation()),
                missingDataCodes, incident.getSnapshotVersion(), incident.getSnapshotHash(),
                incident.getSourceCompletedAt(), incident.getCreatedAt(), incident.getFrozenAt());
    }
}
