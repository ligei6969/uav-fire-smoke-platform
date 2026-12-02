package com.uav.platform.dto;

import tools.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.annotation.JsonInclude;

/** Versioned frame classes. A suppressed candidate is not a negative detection. */
public record EvidenceProvenance(
        int schemaVersion, String filterVersion, int rawDetectionFrameCount,
        int acceptedEvidenceFrameCount, int suppressedDetectionFrameCount,
        int noRawDetectionFrameCount, String confidenceBasis,
        @JsonInclude(JsonInclude.Include.NON_NULL) InferenceMetadata inference) {
    private static final ObjectMapper JSON = new ObjectMapper();

    public EvidenceProvenance(int schemaVersion, String filterVersion, int rawDetectionFrameCount,
                              int acceptedEvidenceFrameCount, int suppressedDetectionFrameCount,
                              int noRawDetectionFrameCount, String confidenceBasis) {
        this(schemaVersion, filterVersion, rawDetectionFrameCount, acceptedEvidenceFrameCount,
                suppressedDetectionFrameCount, noRawDetectionFrameCount, confidenceBasis, null);
    }

    public EvidenceProvenance {
        if (schemaVersion != 1 || filterVersion == null || filterVersion.isBlank() || filterVersion.length() > 100
                || !"ACCEPTED_ALL_BOXES".equals(confidenceBasis)
                || rawDetectionFrameCount < 0 || acceptedEvidenceFrameCount < 0
                || suppressedDetectionFrameCount < 0 || noRawDetectionFrameCount < 0
                || (long) rawDetectionFrameCount != (long) acceptedEvidenceFrameCount + suppressedDetectionFrameCount) {
            throw new IllegalArgumentException("Invalid evidence provenance");
        }
    }

    public void validateTotals(Integer total, Integer accepted) {
        if (total == null || accepted == null || (long) total != (long) rawDetectionFrameCount + noRawDetectionFrameCount
                || accepted != acceptedEvidenceFrameCount) {
            throw new IllegalArgumentException("Evidence counts do not match summary");
        }
    }

    public static String encode(EvidenceProvenance value) {
        return value == null ? null : JSON.writeValueAsString(value);
    }

    public static EvidenceProvenance decode(String json) {
        return json == null || json.isBlank() ? null : JSON.readValue(json, EvidenceProvenance.class);
    }
}
