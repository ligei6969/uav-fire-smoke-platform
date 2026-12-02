package com.uav.platform.dto;

import com.uav.platform.client.SmokeAnalysisClient.VideoSummary;
import com.uav.platform.entity.VideoAnalysisTask;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.ObjectMapper;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class EvidenceProvenanceTest {
    private final ObjectMapper json = new ObjectMapper();

    @Test
    void inferenceMetadataUsesTheSameContractAsPython() throws Exception {
        String encoded = Files.readString(Path.of("../../../configs/contracts/inference-v1.json"));
        var metadata = json.readValue(encoded, InferenceMetadata.class);
        var provenance = new EvidenceProvenance(1, "temporal-quality-v2", 10, 6, 4, 10,
                "ACCEPTED_ALL_BOXES", metadata);
        var saved = EvidenceProvenance.decode(EvidenceProvenance.encode(provenance));
        // JSON 1 and 1.0 represent the same elapsed time; compare typed values.
        assertThat(saved.inference()).isEqualTo(metadata);
        assertThat(saved.inference().weightsSha256()).isEqualTo("a".repeat(64));
    }

    @Test
    void readsTheSameContractAsPythonAndPreservesDatabaseRoundTrip() throws Exception {
        var fixture = json.readTree(Files.readString(Path.of("../../../configs/contracts/evidence-v1.json")));
        String encoded = fixture.get("expected_provenance").toString();
        var provenance = EvidenceProvenance.decode(encoded);
        var summary = new VideoSummary(true, 10, 20, 2, 6, 0.3, 0.1, 0.6, 0.8, 0.6, provenance);
        var task = new VideoAnalysisTask();
        task.setId(88L);
        task.setVideoId(42L);
        task.setStatus("COMPLETED");
        task.setEvidenceProvenanceJson(EvidenceProvenance.encode(summary.evidenceProvenance()));
        assertThat(json.readTree(EvidenceProvenance.encode(VideoAnalysisResponse.from(task).evidenceProvenance())))
                .isEqualTo(fixture.get("expected_provenance"));
        assertThat(provenance.noRawDetectionFrameCount()).isEqualTo(10);
        assertThat(provenance.suppressedDetectionFrameCount()).isEqualTo(4);
    }

    @Test
    void refusesCountsThatDisagreeWithTheSummary() {
        var provenance = new EvidenceProvenance(1, "temporal-quality-v2", 10, 6, 4, 10, "ACCEPTED_ALL_BOXES");
        assertThatThrownBy(() -> new VideoSummary(true, 10, 19, 1.9, 6, 0.3,
                0.1, 0.6, 0.8, 0.6, provenance)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> new EvidenceProvenance(1, "v2", 9, 6, 4, 10, "ACCEPTED_ALL_BOXES"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void legacyResponseDoesNotInventOrSerializeProvenance() {
        var task = new VideoAnalysisTask();
        task.setStatus("COMPLETED");
        var response = VideoAnalysisResponse.from(task);
        assertThat(response.evidenceProvenance()).isNull();
        assertThat(json.readTree(json.writeValueAsString(response)).has("evidenceProvenance")).isFalse();
    }
}
