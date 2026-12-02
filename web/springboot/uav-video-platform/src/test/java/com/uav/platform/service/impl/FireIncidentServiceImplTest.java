package com.uav.platform.service.impl;

import com.uav.platform.client.SmokeAnalysisClient.RemoteArtifact;
import com.uav.platform.config.GeolocationProperties;
import com.uav.platform.dto.FireIncidentCreateRequest;
import com.uav.platform.dto.EvidenceProvenance;
import com.uav.platform.dto.GeoPointResponse;
import com.uav.platform.dto.TelemetrySampleResponse;
import com.uav.platform.dto.TelemetrySnapshotResponse;
import com.uav.platform.dto.VideoAnalysisResponse;
import com.uav.platform.dto.VideoGeolocationResponse;
import com.uav.platform.dto.VideoResponse;
import com.uav.platform.entity.FireIncidentCase;
import com.uav.platform.entity.FireIncidentEvidence;
import com.uav.platform.entity.FireIncidentLocation;
import com.uav.platform.entity.FireIncidentWaypoint;
import com.uav.platform.mapper.FireIncidentCaseMapper;
import com.uav.platform.mapper.FireIncidentEvidenceMapper;
import com.uav.platform.mapper.FireIncidentLocationMapper;
import com.uav.platform.mapper.FireIncidentWaypointMapper;
import com.uav.platform.service.TelemetryService;
import com.uav.platform.service.VideoAnalysisService;
import com.uav.platform.service.VideoGeolocationService;
import com.uav.platform.service.VideoService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import tools.jackson.databind.ObjectMapper;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class FireIncidentServiceImplTest {

    @Test
    void freezesSharedPythonProvenanceInVersionTwoSnapshot() throws Exception {
        prepareSource(true);
        var json = new ObjectMapper();
        var fixture = json.readTree(java.nio.file.Files.readString(
                java.nio.file.Path.of("../../../configs/contracts/evidence-v1.json")));
        var provenance = EvidenceProvenance.decode(fixture.get("expected_provenance").toString());
        var inference = json.readValue(java.nio.file.Files.readString(
                java.nio.file.Path.of("../../../configs/contracts/inference-v1.json")),
                com.uav.platform.dto.InferenceMetadata.class);
        provenance = new EvidenceProvenance(provenance.schemaVersion(), provenance.filterVersion(),
                provenance.rawDetectionFrameCount(), provenance.acceptedEvidenceFrameCount(),
                provenance.suppressedDetectionFrameCount(), provenance.noRawDetectionFrameCount(),
                provenance.confidenceBasis(), inference);
        var now = LocalDateTime.of(2026, 8, 29, 10, 0);
        when(analysisService.getAttempt(42L, 88L)).thenReturn(new VideoAnalysisResponse(
                88L, 42L, "remote-88", "COMPLETED", null, now, now, now,
                true, 10.0, 20, 2.0, 6, 0.3, 0.1, 0.6, 0.8, 0.6,
                "/annotated", "/detections", "/first", "/max", "/last", provenance));
        when(analysisService.loadArtifact(42L, 88L, "detections", null))
                .thenReturn(artifact(fixture.get("artifact").toString()));
        when(geolocationService.locate(anyLong(), anyLong(), anyDouble())).thenReturn(geolocation());

        var result = service.create(new FireIncidentCreateRequest(42L, 88L));
        assertThat(result.snapshotVersion()).isEqualTo(2);
        assertThat(result.evidenceProvenance()).isEqualTo(provenance);
        assertThat(result.evidence()).hasSize(6);
        assertThat(result.meanConfidence()).isEqualTo(0.6);
        var saved = ArgumentCaptor.forClass(FireIncidentCase.class);
        verify(caseMapper).insert(saved.capture());
        assertThat(EvidenceProvenance.decode(saved.getValue().getEvidenceProvenanceJson())).isEqualTo(provenance);
    }

    private FireIncidentCaseMapper caseMapper;
    private FireIncidentEvidenceMapper evidenceMapper;
    private FireIncidentLocationMapper locationMapper;
    private FireIncidentWaypointMapper waypointMapper;
    private VideoService videoService;
    private VideoAnalysisService analysisService;
    private VideoGeolocationService geolocationService;
    private TelemetryService telemetryService;
    private FireIncidentServiceImpl service;

    @BeforeEach
    void setUp() {
        caseMapper = mock(FireIncidentCaseMapper.class);
        evidenceMapper = mock(FireIncidentEvidenceMapper.class);
        locationMapper = mock(FireIncidentLocationMapper.class);
        waypointMapper = mock(FireIncidentWaypointMapper.class);
        videoService = mock(VideoService.class);
        analysisService = mock(VideoAnalysisService.class);
        geolocationService = mock(VideoGeolocationService.class);
        telemetryService = mock(TelemetryService.class);
        when(caseMapper.insert(any(FireIncidentCase.class))).thenReturn(1);
        when(caseMapper.updateById(any(FireIncidentCase.class))).thenReturn(1);
        when(evidenceMapper.insert(any(FireIncidentEvidence.class))).thenReturn(1);
        when(locationMapper.insert(any(FireIncidentLocation.class))).thenReturn(1);
        when(waypointMapper.insert(any(FireIncidentWaypoint.class))).thenReturn(1);
        service = new FireIncidentServiceImpl(
                caseMapper, evidenceMapper, locationMapper, waypointMapper,
                videoService, analysisService, geolocationService, telemetryService,
                new GeolocationProperties(), new ObjectMapper());
    }

    @Test
    void freezesSpecifiedAttemptEvidenceLocationAndWaypoints() {
        prepareSource(true);
        String json = """
                {
                  "width": 1000,
                  "height": 500,
                  "detections": [
                    {"frame_id": 5, "timestamp_sec": 0.5,
                     "boxes": [{"bbox": [0.0, 0.0, 1000.0, 500.0], "confidence": 0.99}]},
                    {"frame_id": 10, "timestamp_sec": 1.0,
                     "boxes": [{"bbox": [10.0, 20.0, 30.0, 40.0], "confidence": 0.81}]},
                    {"frame_id": 20, "timestamp_sec": 2.0,
                     "boxes": [{"bbox": [15.0, 25.0, 35.0, 45.0], "confidence": 0.93}]}
                  ],
                  "evidence_detections": [
                    {"frame_id": 10, "timestamp_sec": 1.0,
                     "boxes": [{"bbox": [10.0, 20.0, 30.0, 40.0], "confidence": 0.81}]},
                    {"frame_id": 20, "timestamp_sec": 2.0,
                     "boxes": [{"bbox": [15.0, 25.0, 35.0, 45.0], "confidence": 0.93}]}
                  ]
                }
                """;
        when(analysisService.loadArtifact(42L, 88L, "detections", null))
                .thenReturn(artifact(json));
        when(geolocationService.locate(42L, 88L, 2.0))
                .thenReturn(geolocation());

        var result = service.create(new FireIncidentCreateRequest(42L, 88L));

        assertThat(result.status()).isEqualTo("READY");
        assertThat(result.analysisTaskId()).isEqualTo(88L);
        assertThat(result.evidence()).hasSize(2);
        assertThat(result.evidence().getFirst().firstDetection()).isTrue();
        assertThat(result.evidence().getLast().maxConfidenceDetection()).isTrue();
        assertThat(result.location().targetLatitude()).isEqualTo(31.231);
        assertThat(result.waypoints()).hasSize(2);
        assertThat(result.snapshotHash()).hasSize(64);
        assertThat(result.missingDataCodes()).isEmpty();

        ArgumentCaptor<FireIncidentCase> caseCaptor =
                ArgumentCaptor.forClass(FireIncidentCase.class);
        verify(caseMapper).updateById(caseCaptor.capture());
        assertThat(caseCaptor.getValue().getAnalysisTaskId()).isEqualTo(88L);
        assertThat(caseCaptor.getValue().getFrozenAt()).isNotNull();
        verify(analysisService).loadArtifact(42L, 88L, "detections", null);
    }

    @Test
    void freezesIncompleteSnapshotWhenDetectionArtifactIsUnavailable() {
        prepareSource(true);
        when(analysisService.loadArtifact(42L, 88L, "detections", null))
                .thenThrow(new IllegalStateException("artifact unavailable"));

        var result = service.create(new FireIncidentCreateRequest(42L, 88L));

        assertThat(result.status()).isEqualTo("INCOMPLETE");
        assertThat(result.missingDataCodes()).contains(
                "DETECTION_ARTIFACT_UNAVAILABLE", "EVIDENCE_MISSING",
                "TARGET_LOCATION_MISSING", "WAYPOINTS_MISSING");
        assertThat(result.evidence()).isEmpty();
        verify(geolocationService, never()).locate(anyLong(), anyLong(), anyDouble());
    }

    @Test
    void returnsExistingFrozenCaseWithoutReadingLatestAnalysis() {
        FireIncidentCase existing = new FireIncidentCase();
        existing.setId(900L);
        existing.setVideoId(42L);
        existing.setAnalysisTaskId(88L);
        existing.setVideoTitle("旧事件");
        existing.setOriginalFilename("old.mp4");
        existing.setStatus("READY");
        existing.setSimulation(true);
        existing.setMissingDataCodes("[]");
        existing.setSnapshotVersion(1);
        existing.setSnapshotHash("a".repeat(64));
        existing.setSourceCompletedAt(LocalDateTime.of(2026, 8, 29, 9, 0));
        existing.setCreatedAt(LocalDateTime.of(2026, 8, 29, 9, 1));
        existing.setFrozenAt(LocalDateTime.of(2026, 8, 29, 9, 1));
        when(caseMapper.selectOne(any())).thenReturn(existing);
        when(caseMapper.selectById(900L)).thenReturn(existing);
        when(evidenceMapper.selectList(any())).thenReturn(List.of());
        when(locationMapper.selectOne(any())).thenReturn(null);
        when(waypointMapper.selectList(any())).thenReturn(List.of());

        var result = service.create(new FireIncidentCreateRequest(42L, 88L));

        assertThat(result.id()).isEqualTo(900L);
        assertThat(result.snapshotHash()).isEqualTo("a".repeat(64));
        assertThat(result.snapshotVersion()).isEqualTo(1);
        assertThat(new ObjectMapper().readTree(new ObjectMapper().writeValueAsString(result))
                .has("evidenceProvenance")).isFalse();
        verify(videoService, never()).getVideo(any());
        verify(analysisService, never()).getAttempt(any(), any());
        verify(caseMapper, never()).insert(any(FireIncidentCase.class));
    }

    private void prepareSource(boolean smokeDetected) {
        LocalDateTime now = LocalDateTime.of(2026, 8, 29, 10, 0);
        when(caseMapper.selectOne(any())).thenReturn(null);
        when(videoService.getVideo(42L)).thenReturn(new VideoResponse(
                42L, "巡检视频", null, "flight.mp4", 100L,
                "video/mp4", "NORMAL", now, now));
        when(analysisService.getAttempt(42L, 88L)).thenReturn(new VideoAnalysisResponse(
                88L, 42L, "remote-88", "COMPLETED", null,
                now.minusMinutes(2), now.minusMinutes(1), now,
                smokeDetected, 10.0, 100, 10.0,
                smokeDetected ? 2 : 0, smokeDetected ? 0.02 : 0.0,
                smokeDetected ? 1.0 : null, smokeDetected ? 2.0 : null,
                smokeDetected ? 0.93 : null, smokeDetected ? 0.87 : null,
                "/annotated", "/detections", "/first", "/max", "/last", null));
        TelemetrySampleResponse telemetry = telemetry();
        when(telemetryService.snapshot()).thenReturn(new TelemetrySnapshotResponse(
                telemetry, List.of(telemetry), null, List.of(), List.of(), true));
    }

    private RemoteArtifact artifact(String json) {
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        return new RemoteArtifact(new ByteArrayInputStream(bytes), 200,
                "application/json", bytes.length, null, "bytes");
    }

    private TelemetrySampleResponse telemetry() {
        return new TelemetrySampleResponse(7L,
                Instant.parse("2026-08-29T02:00:02Z"),
                31.2304, 121.4737, 90.0, 10.0, -45.0, 12.0);
    }

    private VideoGeolocationResponse geolocation() {
        return new VideoGeolocationResponse(
                42L, 88L, 2.0, "LOCATED", true, true,
                20, 2.0, 0.93,
                new VideoGeolocationResponse.DetectionBoxResponse(
                        15, 25, 35, 45, 1000, 500),
                telemetry(),
                new GeoPointResponse("target", "疑似烟雾", 31.231, 121.474,
                        0.0, 0.93),
                List.of(
                        new GeoPointResponse("wp-1", "复查航点1", 31.2314,
                                121.474, 65.0, null),
                        new GeoPointResponse("wp-2", "复查航点2", 31.231,
                                121.4744, 65.0, null)),
                60.0, 20.0, 63.25, 5.0, true, "LEGACY_RAW");
    }
}
