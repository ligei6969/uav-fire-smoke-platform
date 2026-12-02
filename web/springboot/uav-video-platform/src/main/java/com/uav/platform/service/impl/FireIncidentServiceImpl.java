package com.uav.platform.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.toolkit.IdWorker;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.uav.platform.client.SmokeAnalysisClient.RemoteArtifact;
import com.uav.platform.config.GeolocationProperties;
import com.uav.platform.dto.FireIncidentCreateRequest;
import com.uav.platform.dto.EvidenceProvenance;
import com.uav.platform.dto.FireIncidentEvidenceResponse;
import com.uav.platform.dto.FireIncidentLocationResponse;
import com.uav.platform.dto.FireIncidentResponse;
import com.uav.platform.dto.FireIncidentSummaryResponse;
import com.uav.platform.dto.FireIncidentWaypointResponse;
import com.uav.platform.dto.GeoPointResponse;
import com.uav.platform.dto.TelemetrySampleResponse;
import com.uav.platform.dto.VideoAnalysisResponse;
import com.uav.platform.dto.VideoGeolocationResponse;
import com.uav.platform.dto.VideoResponse;
import com.uav.platform.entity.FireIncidentCase;
import com.uav.platform.entity.FireIncidentEvidence;
import com.uav.platform.entity.FireIncidentLocation;
import com.uav.platform.entity.FireIncidentWaypoint;
import com.uav.platform.exception.BusinessException;
import com.uav.platform.mapper.FireIncidentCaseMapper;
import com.uav.platform.mapper.FireIncidentEvidenceMapper;
import com.uav.platform.mapper.FireIncidentLocationMapper;
import com.uav.platform.mapper.FireIncidentWaypointMapper;
import com.uav.platform.service.FireIncidentService;
import com.uav.platform.service.TelemetryService;
import com.uav.platform.service.VideoAnalysisService;
import com.uav.platform.service.VideoGeolocationService;
import com.uav.platform.service.VideoService;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** 以分析批次为边界构建一次性冻结的火情事件快照。 */
@Service
public class FireIncidentServiceImpl implements FireIncidentService {

    private static final String CREATED = "CREATED";
    private static final String READY = "READY";
    private static final String INCOMPLETE = "INCOMPLETE";
    private static final int SNAPSHOT_VERSION = 1;

    private final FireIncidentCaseMapper caseMapper;
    private final FireIncidentEvidenceMapper evidenceMapper;
    private final FireIncidentLocationMapper locationMapper;
    private final FireIncidentWaypointMapper waypointMapper;
    private final VideoService videoService;
    private final VideoAnalysisService analysisService;
    private final VideoGeolocationService geolocationService;
    private final TelemetryService telemetryService;
    private final GeolocationProperties geolocationProperties;
    private final ObjectMapper objectMapper;

    public FireIncidentServiceImpl(
            FireIncidentCaseMapper caseMapper,
            FireIncidentEvidenceMapper evidenceMapper,
            FireIncidentLocationMapper locationMapper,
            FireIncidentWaypointMapper waypointMapper,
            VideoService videoService,
            VideoAnalysisService analysisService,
            VideoGeolocationService geolocationService,
            TelemetryService telemetryService,
            GeolocationProperties geolocationProperties,
            ObjectMapper objectMapper) {
        this.caseMapper = caseMapper;
        this.evidenceMapper = evidenceMapper;
        this.locationMapper = locationMapper;
        this.waypointMapper = waypointMapper;
        this.videoService = videoService;
        this.analysisService = analysisService;
        this.geolocationService = geolocationService;
        this.telemetryService = telemetryService;
        this.geolocationProperties = geolocationProperties;
        this.objectMapper = objectMapper;
    }

    @Override
    @Transactional
    public synchronized FireIncidentResponse create(FireIncidentCreateRequest request) {
        FireIncidentCase existing = findByAnalysisTask(request.analysisTaskId());
        if (existing != null) {
            if (!request.videoId().equals(existing.getVideoId())) {
                throw new BusinessException(HttpStatus.CONFLICT,
                        "分析批次已经绑定到其他视频事件");
            }
            return get(existing.getId());
        }

        VideoResponse video = videoService.getVideo(request.videoId());
        VideoAnalysisResponse analysis = analysisService.getAttempt(
                request.videoId(), request.analysisTaskId());
        if (!"COMPLETED".equals(analysis.status()) || analysis.completedAt() == null) {
            throw new BusinessException(HttpStatus.CONFLICT, "分析批次尚未完成");
        }

        LocalDateTime now = LocalDateTime.now();
        FireIncidentCase incident = new FireIncidentCase();
        incident.setId(IdWorker.getId());
        incident.setVideoId(video.id());
        incident.setAnalysisTaskId(analysis.attemptId());
        incident.setVideoTitle(video.title());
        incident.setOriginalFilename(video.originalFilename());
        incident.setStatus(CREATED);
        copyAnalysis(incident, analysis);
        incident.setSimulation(readSimulationFlag());
        incident.setMissingDataCodes("[]");
        incident.setSnapshotVersion(analysis.evidenceProvenance() == null ? SNAPSHOT_VERSION : 2);
        incident.setSourceCompletedAt(analysis.completedAt());
        incident.setCreatedAt(now);
        if (caseMapper.insert(incident) != 1) {
            throw new BusinessException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "火情事件保存失败");
        }

        List<String> missing = new ArrayList<>();
        if (analysis.smokeDetected() == null || analysis.fps() == null
                || analysis.frameCount() == null || analysis.durationSec() == null
                || analysis.positiveFrameCount() == null
                || analysis.positiveFrameRatio() == null) {
            addMissing(missing, "ANALYSIS_SUMMARY_MISSING");
        }
        List<FireIncidentEvidence> evidence = buildEvidence(
                incident, analysis, now, missing);
        evidence.forEach(this::insertEvidence);

        FireIncidentLocation location = null;
        List<FireIncidentWaypoint> waypoints = new ArrayList<>();
        if (Boolean.TRUE.equals(analysis.smokeDetected())) {
            if (evidence.isEmpty()) {
                addMissing(missing, "TARGET_LOCATION_MISSING");
                addMissing(missing, "WAYPOINTS_MISSING");
            } else {
                FireIncidentEvidence strongest = evidence.stream()
                        .max(Comparator.comparingDouble(FireIncidentEvidence::getConfidence))
                        .orElseThrow();
                LocationBuildResult built = buildLocation(
                        incident, strongest.getVideoTimeSec(), now, missing);
                location = built.location();
                waypoints = built.waypoints();
                if (location != null) {
                    insertLocation(location);
                    incident.setSimulation(location.getSimulation());
                }
                waypoints.forEach(this::insertWaypoint);
            }
        }

        incident.setMissingDataCodes(writeCodes(missing));
        incident.setStatus(missing.isEmpty() ? READY : INCOMPLETE);
        incident.setFrozenAt(LocalDateTime.now());
        incident.setSnapshotHash(hashSnapshot(incident, evidence, location, waypoints));
        if (caseMapper.updateById(incident) != 1) {
            throw new BusinessException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "火情事件冻结失败");
        }
        return toResponse(incident, evidence, location, waypoints);
    }

    @Override
    public List<FireIncidentSummaryResponse> list() {
        return caseMapper.selectList(new LambdaQueryWrapper<FireIncidentCase>()
                        .orderByDesc(FireIncidentCase::getCreatedAt))
                .stream()
                .map(item -> FireIncidentSummaryResponse.from(
                        item, readCodes(item.getMissingDataCodes())))
                .toList();
    }

    @Override
    public FireIncidentResponse get(Long caseId) {
        FireIncidentCase incident = requireCase(caseId);
        List<FireIncidentEvidence> evidence = selectEvidence(caseId);
        FireIncidentLocation location = selectLocation(caseId);
        List<FireIncidentWaypoint> waypoints = selectWaypoints(caseId);
        return toResponse(incident, evidence, location, waypoints);
    }

    @Override
    public List<FireIncidentEvidenceResponse> getEvidence(Long caseId) {
        FireIncidentCase incident = requireCase(caseId);
        return selectEvidence(caseId).stream()
                .map(item -> FireIncidentEvidenceResponse.from(
                        item, incident.getVideoId(), incident.getAnalysisTaskId()))
                .toList();
    }

    @Override
    public FireIncidentLocationResponse getLocation(Long caseId) {
        requireCase(caseId);
        return FireIncidentLocationResponse.from(selectLocation(caseId));
    }

    @Override
    public List<FireIncidentWaypointResponse> getWaypoints(Long caseId) {
        requireCase(caseId);
        return selectWaypoints(caseId).stream()
                .map(FireIncidentWaypointResponse::from)
                .toList();
    }

    private void copyAnalysis(
            FireIncidentCase incident,
            VideoAnalysisResponse analysis) {
        incident.setSmokeDetected(analysis.smokeDetected());
        incident.setFps(analysis.fps());
        incident.setFrameCount(analysis.frameCount());
        incident.setDurationSec(analysis.durationSec());
        incident.setPositiveFrameCount(analysis.positiveFrameCount());
        incident.setPositiveFrameRatio(analysis.positiveFrameRatio());
        incident.setFirstDetectionSec(analysis.firstDetectionSec());
        incident.setLastDetectionSec(analysis.lastDetectionSec());
        incident.setMaxConfidence(analysis.maxConfidence());
        incident.setMeanConfidence(analysis.meanConfidence());
        incident.setEvidenceProvenanceJson(EvidenceProvenance.encode(analysis.evidenceProvenance()));
    }

    private boolean readSimulationFlag() {
        try {
            return telemetryService.snapshot().simulation();
        } catch (RuntimeException ignored) {
            return true;
        }
    }

    private List<FireIncidentEvidence> buildEvidence(
            FireIncidentCase incident,
            VideoAnalysisResponse analysis,
            LocalDateTime now,
            List<String> missing) {
        if (!Boolean.TRUE.equals(analysis.smokeDetected())) {
            return List.of();
        }
        DetectionArtifact artifact;
        try {
            artifact = readArtifact(incident.getVideoId(), incident.getAnalysisTaskId());
        } catch (RuntimeException exception) {
            addMissing(missing, "DETECTION_ARTIFACT_UNAVAILABLE");
            addMissing(missing, "EVIDENCE_MISSING");
            return List.of();
        }

        Map<Integer, EvidenceCandidate> candidates = new LinkedHashMap<>();
        List<DetectionFrame> evidenceFrames = artifact.evidenceDetections() != null
                ? artifact.evidenceDetections()
                : artifact.detections();
        for (DetectionFrame frame : evidenceFrames) {
            DetectionBox strongest = strongestBox(frame.boxes());
            if (frame.frameId() < 0 || !Double.isFinite(frame.timestampSec())
                    || strongest == null) {
                continue;
            }
            EvidenceCandidate candidate = new EvidenceCandidate(
                    frame.frameId(), frame.timestampSec(), strongest);
            candidates.merge(frame.frameId(), candidate,
                    (left, right) -> right.box().confidence() > left.box().confidence()
                            ? right : left);
        }
        List<EvidenceCandidate> ordered = candidates.values().stream()
                .sorted(Comparator.comparingDouble(EvidenceCandidate::videoTimeSec))
                .toList();
        if (ordered.isEmpty()) {
            addMissing(missing, "EVIDENCE_MISSING");
            return List.of();
        }
        EvidenceCandidate first = ordered.getFirst();
        EvidenceCandidate last = ordered.getLast();
        EvidenceCandidate maximum = ordered.stream()
                .max(Comparator.comparingDouble(item -> item.box().confidence()))
                .orElseThrow();

        List<FireIncidentEvidence> result = new ArrayList<>();
        for (EvidenceCandidate candidate : ordered) {
            FireIncidentEvidence item = new FireIncidentEvidence();
            item.setId(IdWorker.getId());
            item.setCaseId(incident.getId());
            item.setFrameId(candidate.frameId());
            item.setVideoTimeSec(candidate.videoTimeSec());
            item.setConfidence(candidate.box().confidence());
            item.setBboxLeft(candidate.box().bbox().get(0));
            item.setBboxTop(candidate.box().bbox().get(1));
            item.setBboxRight(candidate.box().bbox().get(2));
            item.setBboxBottom(candidate.box().bbox().get(3));
            item.setImageWidth(artifact.width());
            item.setImageHeight(artifact.height());
            item.setFirstDetection(candidate == first);
            item.setMaxConfidenceDetection(candidate == maximum);
            item.setLastDetection(candidate == last);
            item.setFirstKeyframePath(candidate == first ? analysis.firstKeyframeUrl() : null);
            item.setMaxKeyframePath(candidate == maximum ? analysis.maxKeyframeUrl() : null);
            item.setLastKeyframePath(candidate == last ? analysis.lastKeyframeUrl() : null);
            item.setCreatedAt(now);
            result.add(item);
        }
        return List.copyOf(result);
    }

    private DetectionArtifact readArtifact(Long videoId, Long analysisTaskId) {
        long configuredLimit = geolocationProperties.getMaxDetectionArtifactBytes();
        int limit = (int) Math.min(
                Math.max(1024L, configuredLimit), Integer.MAX_VALUE - 1L);
        try (RemoteArtifact remote = analysisService.loadArtifact(
                videoId, analysisTaskId, "detections", null)) {
            if (remote.statusCode() != 200) {
                throw new BusinessException(HttpStatus.BAD_GATEWAY,
                        "检测结果接口返回异常状态：" + remote.statusCode());
            }
            if (remote.contentLength() > limit) {
                throw new BusinessException(HttpStatus.PAYLOAD_TOO_LARGE,
                        "检测结果文件超过事件快照读取上限");
            }
            byte[] payload = remote.body().readNBytes(limit + 1);
            if (payload.length > limit) {
                throw new BusinessException(HttpStatus.PAYLOAD_TOO_LARGE,
                        "检测结果文件超过事件快照读取上限");
            }
            DetectionArtifact artifact = objectMapper.readValue(payload, DetectionArtifact.class);
            if (artifact.width() <= 1 || artifact.height() <= 1
                    || (artifact.detections() == null
                    && artifact.evidenceDetections() == null)) {
                throw new BusinessException(HttpStatus.BAD_GATEWAY,
                        "检测结果缺少图像尺寸或检测帧");
            }
            return artifact;
        } catch (IOException exception) {
            throw new BusinessException(HttpStatus.BAD_GATEWAY,
                    "检测结果读取失败", exception);
        }
    }

    private DetectionBox strongestBox(List<DetectionBox> boxes) {
        if (boxes == null) {
            return null;
        }
        return boxes.stream()
                .filter(box -> box != null && box.bbox() != null
                        && box.bbox().size() == 4
                        && Double.isFinite(box.confidence())
                        && box.bbox().stream().allMatch(Double::isFinite))
                .max(Comparator.comparingDouble(DetectionBox::confidence))
                .orElse(null);
    }

    private LocationBuildResult buildLocation(
            FireIncidentCase incident,
            double videoTimeSec,
            LocalDateTime now,
            List<String> missing) {
        VideoGeolocationResponse geolocation;
        try {
            geolocation = geolocationService.locate(
                    incident.getVideoId(), incident.getAnalysisTaskId(), videoTimeSec);
        } catch (RuntimeException exception) {
            addMissing(missing, "TELEMETRY_SNAPSHOT_MISSING");
            addMissing(missing, "TARGET_LOCATION_MISSING");
            addMissing(missing, "WAYPOINTS_MISSING");
            return new LocationBuildResult(null, List.of());
        }

        FireIncidentLocation location = new FireIncidentLocation();
        location.setId(IdWorker.getId());
        location.setCaseId(incident.getId());
        location.setStatus(geolocation.status());
        location.setDetected(geolocation.detected());
        location.setGeolocated(geolocation.geolocated());
        location.setSimulation(geolocation.simulation());
        location.setNorthOffsetM(geolocation.northOffsetM());
        location.setEastOffsetM(geolocation.eastOffsetM());
        location.setHorizontalDistanceM(geolocation.horizontalDistanceM());
        location.setReferenceErrorM(geolocation.referenceErrorM());
        location.setCreatedAt(now);

        TelemetrySampleResponse telemetry = geolocation.telemetry();
        if (telemetry == null) {
            addMissing(missing, "TELEMETRY_SNAPSHOT_MISSING");
        } else {
            location.setTelemetrySequence(telemetry.sequence());
            location.setTelemetryTimestamp(LocalDateTime.ofInstant(
                    telemetry.timestamp(), ZoneOffset.UTC));
            location.setDroneLatitude(telemetry.latitude());
            location.setDroneLongitude(telemetry.longitude());
            location.setDroneAltitudeM(telemetry.altitudeM());
            location.setHeadingDeg(telemetry.headingDeg());
            location.setGimbalPitchDeg(telemetry.gimbalPitchDeg());
            location.setSpeedMps(telemetry.speedMps());
        }
        if (!geolocation.geolocated() || geolocation.target() == null) {
            addMissing(missing, "TARGET_LOCATION_MISSING");
        } else {
            location.setTargetLatitude(geolocation.target().latitude());
            location.setTargetLongitude(geolocation.target().longitude());
            location.setTargetAltitudeM(geolocation.target().altitudeM());
        }

        List<FireIncidentWaypoint> waypoints = new ArrayList<>();
        int sequence = 1;
        for (GeoPointResponse point : geolocation.missionWaypoints() == null
                ? List.<GeoPointResponse>of() : geolocation.missionWaypoints()) {
            FireIncidentWaypoint waypoint = new FireIncidentWaypoint();
            waypoint.setId(IdWorker.getId());
            waypoint.setCaseId(incident.getId());
            waypoint.setSequenceNo(sequence++);
            waypoint.setSourceId(point.id());
            waypoint.setLabel(point.label());
            waypoint.setLatitude(point.latitude());
            waypoint.setLongitude(point.longitude());
            waypoint.setAltitudeM(point.altitudeM());
            waypoint.setConfidence(point.confidence());
            waypoint.setSimulation(geolocation.simulation());
            waypoint.setCreatedAt(now);
            waypoints.add(waypoint);
        }
        if (waypoints.isEmpty()) {
            addMissing(missing, "WAYPOINTS_MISSING");
        }
        return new LocationBuildResult(location, List.copyOf(waypoints));
    }

    private FireIncidentResponse toResponse(
            FireIncidentCase incident,
            List<FireIncidentEvidence> evidence,
            FireIncidentLocation location,
            List<FireIncidentWaypoint> waypoints) {
        return new FireIncidentResponse(
                incident.getId(), incident.getVideoId(), incident.getAnalysisTaskId(),
                incident.getVideoTitle(), incident.getOriginalFilename(), incident.getStatus(),
                incident.getSmokeDetected(), incident.getFps(), incident.getFrameCount(),
                incident.getDurationSec(), incident.getPositiveFrameCount(),
                incident.getPositiveFrameRatio(), incident.getFirstDetectionSec(),
                incident.getLastDetectionSec(), incident.getMaxConfidence(),
                incident.getMeanConfidence(), Boolean.TRUE.equals(incident.getSimulation()),
                readCodes(incident.getMissingDataCodes()), incident.getSnapshotVersion(),
                incident.getSnapshotHash(), incident.getSourceCompletedAt(),
                incident.getCreatedAt(), incident.getFrozenAt(),
                evidence.stream().map(item -> FireIncidentEvidenceResponse.from(
                        item, incident.getVideoId(), incident.getAnalysisTaskId())).toList(),
                FireIncidentLocationResponse.from(location),
                waypoints.stream().map(FireIncidentWaypointResponse::from).toList(),
                EvidenceProvenance.decode(incident.getEvidenceProvenanceJson()));
    }

    private FireIncidentCase requireCase(Long caseId) {
        if (caseId == null || caseId <= 0L) {
            throw new BusinessException(HttpStatus.NOT_FOUND, "火情事件不存在");
        }
        FireIncidentCase incident = caseMapper.selectById(caseId);
        if (incident == null) {
            throw new BusinessException(HttpStatus.NOT_FOUND, "火情事件不存在");
        }
        return incident;
    }

    private FireIncidentCase findByAnalysisTask(Long analysisTaskId) {
        return caseMapper.selectOne(new LambdaQueryWrapper<FireIncidentCase>()
                .eq(FireIncidentCase::getAnalysisTaskId, analysisTaskId)
                .last("LIMIT 1"));
    }

    private List<FireIncidentEvidence> selectEvidence(Long caseId) {
        return evidenceMapper.selectList(new LambdaQueryWrapper<FireIncidentEvidence>()
                .eq(FireIncidentEvidence::getCaseId, caseId)
                .orderByAsc(FireIncidentEvidence::getVideoTimeSec));
    }

    private FireIncidentLocation selectLocation(Long caseId) {
        return locationMapper.selectOne(new LambdaQueryWrapper<FireIncidentLocation>()
                .eq(FireIncidentLocation::getCaseId, caseId)
                .last("LIMIT 1"));
    }

    private List<FireIncidentWaypoint> selectWaypoints(Long caseId) {
        return waypointMapper.selectList(new LambdaQueryWrapper<FireIncidentWaypoint>()
                .eq(FireIncidentWaypoint::getCaseId, caseId)
                .orderByAsc(FireIncidentWaypoint::getSequenceNo));
    }

    private void insertEvidence(FireIncidentEvidence evidence) {
        if (evidenceMapper.insert(evidence) != 1) {
            throw new BusinessException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "事件证据保存失败");
        }
    }

    private void insertLocation(FireIncidentLocation location) {
        if (locationMapper.insert(location) != 1) {
            throw new BusinessException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "事件定位保存失败");
        }
    }

    private void insertWaypoint(FireIncidentWaypoint waypoint) {
        if (waypointMapper.insert(waypoint) != 1) {
            throw new BusinessException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "复查航点保存失败");
        }
    }

    private void addMissing(List<String> missing, String code) {
        if (!missing.contains(code)) {
            missing.add(code);
        }
    }

    private String writeCodes(List<String> codes) {
        try {
            return objectMapper.writeValueAsString(codes);
        } catch (JacksonException exception) {
            throw new IllegalStateException("缺失数据代码序列化失败", exception);
        }
    }

    private List<String> readCodes(String json) {
        if (json == null || json.isBlank()) {
            return List.of();
        }
        try {
            return objectMapper.readValue(
                    json, objectMapper.getTypeFactory()
                            .constructCollectionType(List.class, String.class));
        } catch (JacksonException exception) {
            throw new IllegalStateException("缺失数据代码读取失败", exception);
        }
    }

    private String hashSnapshot(
            FireIncidentCase incident,
            List<FireIncidentEvidence> evidence,
            FireIncidentLocation location,
            List<FireIncidentWaypoint> waypoints) {
        StringBuilder canonical = new StringBuilder();
        append(canonical, incident.getVideoId(), incident.getAnalysisTaskId(),
                incident.getVideoTitle(), incident.getOriginalFilename(),
                incident.getSmokeDetected(), incident.getFps(), incident.getFrameCount(),
                incident.getDurationSec(), incident.getPositiveFrameCount(),
                incident.getPositiveFrameRatio(), incident.getFirstDetectionSec(),
                incident.getLastDetectionSec(), incident.getMaxConfidence(),
                incident.getMeanConfidence(), incident.getSimulation(),
                incident.getMissingDataCodes(), incident.getSnapshotVersion(),
                incident.getSourceCompletedAt());
        // Version 1 hashing stays byte-for-byte compatible with existing incidents.
        if (incident.getSnapshotVersion() >= 2) append(canonical, incident.getEvidenceProvenanceJson());
        evidence.forEach(item -> append(canonical, item.getFrameId(),
                item.getVideoTimeSec(), item.getConfidence(), item.getBboxLeft(),
                item.getBboxTop(), item.getBboxRight(), item.getBboxBottom(),
                item.getImageWidth(), item.getImageHeight(), item.getFirstDetection(),
                item.getMaxConfidenceDetection(), item.getLastDetection(),
                item.getFirstKeyframePath(), item.getMaxKeyframePath(),
                item.getLastKeyframePath()));
        if (location != null) {
            append(canonical, location.getStatus(), location.getDetected(),
                    location.getGeolocated(), location.getTelemetrySequence(),
                    location.getTelemetryTimestamp(), location.getDroneLatitude(),
                    location.getDroneLongitude(), location.getDroneAltitudeM(),
                    location.getHeadingDeg(), location.getGimbalPitchDeg(),
                    location.getSpeedMps(), location.getTargetLatitude(),
                    location.getTargetLongitude(), location.getTargetAltitudeM(),
                    location.getNorthOffsetM(), location.getEastOffsetM(),
                    location.getHorizontalDistanceM(), location.getReferenceErrorM(),
                    location.getSimulation());
        }
        waypoints.forEach(item -> append(canonical, item.getSequenceNo(),
                item.getSourceId(), item.getLabel(), item.getLatitude(),
                item.getLongitude(), item.getAltitudeM(), item.getConfidence(),
                item.getSimulation()));
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(canonical.toString().getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("当前 JVM 不支持 SHA-256", exception);
        }
    }

    private void append(StringBuilder target, Object... values) {
        for (Object value : values) {
            String text = String.valueOf(value);
            target.append(text.length()).append(':').append(text).append('|');
        }
    }

    private record EvidenceCandidate(
            int frameId,
            double videoTimeSec,
            DetectionBox box) {
    }

    private record LocationBuildResult(
            FireIncidentLocation location,
            List<FireIncidentWaypoint> waypoints) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    private record DetectionArtifact(
            @JsonProperty("width") int width,
            @JsonProperty("height") int height,
            @JsonProperty("detections") List<DetectionFrame> detections,
            @JsonProperty("evidence_detections")
            List<DetectionFrame> evidenceDetections) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    private record DetectionFrame(
            @JsonProperty("frame_id") int frameId,
            @JsonProperty("timestamp_sec") double timestampSec,
            @JsonProperty("boxes") List<DetectionBox> boxes) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    private record DetectionBox(
            @JsonProperty("bbox") List<Double> bbox,
            @JsonProperty("confidence") double confidence) {
    }
}
