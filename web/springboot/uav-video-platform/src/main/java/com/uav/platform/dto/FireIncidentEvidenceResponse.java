package com.uav.platform.dto;

import com.uav.platform.entity.FireIncidentEvidence;
import tools.jackson.databind.annotation.JsonSerialize;
import tools.jackson.databind.ser.std.ToStringSerializer;

/** 一个冻结的检测帧证据。 */
public record FireIncidentEvidenceResponse(
        @JsonSerialize(using = ToStringSerializer.class) Long id,
        int frameId,
        double videoTimeSec,
        double confidence,
        VideoGeolocationResponse.DetectionBoxResponse detectionBox,
        boolean firstDetection,
        boolean maxConfidenceDetection,
        boolean lastDetection,
        String firstKeyframeUrl,
        String maxKeyframeUrl,
        String lastKeyframeUrl,
        String videoEvidenceUrl) {

    public static FireIncidentEvidenceResponse from(
            FireIncidentEvidence evidence,
            Long videoId,
            Long analysisTaskId) {
        String mediaBase = "/media/videos/" + videoId + "/analysis/keyframes/";
        String query = "?attempt=" + analysisTaskId;
        String videoUrl = "/videos/" + videoId
                + "?attempt=" + analysisTaskId
                + "&timeSec=" + evidence.getVideoTimeSec();
        return new FireIncidentEvidenceResponse(
                evidence.getId(), evidence.getFrameId(), evidence.getVideoTimeSec(),
                evidence.getConfidence(),
                new VideoGeolocationResponse.DetectionBoxResponse(
                        evidence.getBboxLeft(), evidence.getBboxTop(),
                        evidence.getBboxRight(), evidence.getBboxBottom(),
                        evidence.getImageWidth(), evidence.getImageHeight()),
                Boolean.TRUE.equals(evidence.getFirstDetection()),
                Boolean.TRUE.equals(evidence.getMaxConfidenceDetection()),
                Boolean.TRUE.equals(evidence.getLastDetection()),
                url(evidence.getFirstKeyframePath(), mediaBase + "first" + query),
                url(evidence.getMaxKeyframePath(), mediaBase + "max" + query),
                url(evidence.getLastKeyframePath(), mediaBase + "last" + query),
                videoUrl);
    }

    private static String url(String path, String value) {
        return path == null || path.isBlank() ? null : value;
    }
}
