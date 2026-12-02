package com.uav.platform.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

import java.time.LocalDateTime;

/** 创建后冻结的火情事件主快照。 */
@TableName("fire_incident_case")
public class FireIncidentCase {

    @TableId
    private Long id;
    private Long videoId;
    private Long analysisTaskId;
    private String videoTitle;
    private String originalFilename;
    private String status;
    private Boolean smokeDetected;
    private Double fps;
    private Integer frameCount;
    private Double durationSec;
    private Integer positiveFrameCount;
    private Double positiveFrameRatio;
    private Double firstDetectionSec;
    private Double lastDetectionSec;
    private Double maxConfidence;
    private Double meanConfidence;
    private String evidenceProvenanceJson;
    private Boolean simulation;
    private String missingDataCodes;
    private Integer snapshotVersion;
    private String snapshotHash;
    private LocalDateTime sourceCompletedAt;
    private LocalDateTime createdAt;
    private LocalDateTime frozenAt;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getVideoId() { return videoId; }
    public void setVideoId(Long videoId) { this.videoId = videoId; }
    public Long getAnalysisTaskId() { return analysisTaskId; }
    public void setAnalysisTaskId(Long analysisTaskId) { this.analysisTaskId = analysisTaskId; }
    public String getVideoTitle() { return videoTitle; }
    public void setVideoTitle(String videoTitle) { this.videoTitle = videoTitle; }
    public String getOriginalFilename() { return originalFilename; }
    public void setOriginalFilename(String originalFilename) { this.originalFilename = originalFilename; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public Boolean getSmokeDetected() { return smokeDetected; }
    public void setSmokeDetected(Boolean smokeDetected) { this.smokeDetected = smokeDetected; }
    public Double getFps() { return fps; }
    public void setFps(Double fps) { this.fps = fps; }
    public Integer getFrameCount() { return frameCount; }
    public void setFrameCount(Integer frameCount) { this.frameCount = frameCount; }
    public Double getDurationSec() { return durationSec; }
    public void setDurationSec(Double durationSec) { this.durationSec = durationSec; }
    public Integer getPositiveFrameCount() { return positiveFrameCount; }
    public void setPositiveFrameCount(Integer positiveFrameCount) { this.positiveFrameCount = positiveFrameCount; }
    public Double getPositiveFrameRatio() { return positiveFrameRatio; }
    public void setPositiveFrameRatio(Double positiveFrameRatio) { this.positiveFrameRatio = positiveFrameRatio; }
    public Double getFirstDetectionSec() { return firstDetectionSec; }
    public void setFirstDetectionSec(Double firstDetectionSec) { this.firstDetectionSec = firstDetectionSec; }
    public Double getLastDetectionSec() { return lastDetectionSec; }
    public void setLastDetectionSec(Double lastDetectionSec) { this.lastDetectionSec = lastDetectionSec; }
    public Double getMaxConfidence() { return maxConfidence; }
    public void setMaxConfidence(Double maxConfidence) { this.maxConfidence = maxConfidence; }
    public Double getMeanConfidence() { return meanConfidence; }
    public String getEvidenceProvenanceJson() { return evidenceProvenanceJson; }
    public void setEvidenceProvenanceJson(String value) { this.evidenceProvenanceJson = value; }
    public void setMeanConfidence(Double meanConfidence) { this.meanConfidence = meanConfidence; }
    public Boolean getSimulation() { return simulation; }
    public void setSimulation(Boolean simulation) { this.simulation = simulation; }
    public String getMissingDataCodes() { return missingDataCodes; }
    public void setMissingDataCodes(String missingDataCodes) { this.missingDataCodes = missingDataCodes; }
    public Integer getSnapshotVersion() { return snapshotVersion; }
    public void setSnapshotVersion(Integer snapshotVersion) { this.snapshotVersion = snapshotVersion; }
    public String getSnapshotHash() { return snapshotHash; }
    public void setSnapshotHash(String snapshotHash) { this.snapshotHash = snapshotHash; }
    public LocalDateTime getSourceCompletedAt() { return sourceCompletedAt; }
    public void setSourceCompletedAt(LocalDateTime sourceCompletedAt) { this.sourceCompletedAt = sourceCompletedAt; }
    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
    public LocalDateTime getFrozenAt() { return frozenAt; }
    public void setFrozenAt(LocalDateTime frozenAt) { this.frozenAt = frozenAt; }
}
