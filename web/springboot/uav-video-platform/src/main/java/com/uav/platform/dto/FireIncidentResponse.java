package com.uav.platform.dto;

import tools.jackson.databind.annotation.JsonSerialize;
import com.fasterxml.jackson.annotation.JsonInclude;
import tools.jackson.databind.ser.std.ToStringSerializer;

import java.time.LocalDateTime;
import java.util.List;

/** 完整火情事件快照，供页面和未来 Agent 只读消费。 */
public record FireIncidentResponse(
        @JsonSerialize(using = ToStringSerializer.class) Long id,
        @JsonSerialize(using = ToStringSerializer.class) Long videoId,
        @JsonSerialize(using = ToStringSerializer.class) Long analysisTaskId,
        String videoTitle,
        String originalFilename,
        String status,
        Boolean smokeDetected,
        Double fps,
        Integer frameCount,
        Double durationSec,
        Integer positiveFrameCount,
        Double positiveFrameRatio,
        Double firstDetectionSec,
        Double lastDetectionSec,
        Double maxConfidence,
        Double meanConfidence,
        boolean simulation,
        List<String> missingDataCodes,
        int snapshotVersion,
        String snapshotHash,
        LocalDateTime sourceCompletedAt,
        LocalDateTime createdAt,
        LocalDateTime frozenAt,
        List<FireIncidentEvidenceResponse> evidence,
        FireIncidentLocationResponse location,
        List<FireIncidentWaypointResponse> waypoints,
        @JsonInclude(JsonInclude.Include.NON_NULL) EvidenceProvenance evidenceProvenance) {
}
