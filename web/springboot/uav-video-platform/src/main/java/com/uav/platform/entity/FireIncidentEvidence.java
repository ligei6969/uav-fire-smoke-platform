package com.uav.platform.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

import java.time.LocalDateTime;

/** 一个检测帧在火情事件中的不可变证据。 */
@TableName("fire_incident_evidence")
public class FireIncidentEvidence {

    @TableId
    private Long id;
    private Long caseId;
    private Integer frameId;
    private Double videoTimeSec;
    private Double confidence;
    private Double bboxLeft;
    private Double bboxTop;
    private Double bboxRight;
    private Double bboxBottom;
    private Integer imageWidth;
    private Integer imageHeight;
    private Boolean firstDetection;
    private Boolean maxConfidenceDetection;
    private Boolean lastDetection;
    private String firstKeyframePath;
    private String maxKeyframePath;
    private String lastKeyframePath;
    private LocalDateTime createdAt;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getCaseId() { return caseId; }
    public void setCaseId(Long caseId) { this.caseId = caseId; }
    public Integer getFrameId() { return frameId; }
    public void setFrameId(Integer frameId) { this.frameId = frameId; }
    public Double getVideoTimeSec() { return videoTimeSec; }
    public void setVideoTimeSec(Double videoTimeSec) { this.videoTimeSec = videoTimeSec; }
    public Double getConfidence() { return confidence; }
    public void setConfidence(Double confidence) { this.confidence = confidence; }
    public Double getBboxLeft() { return bboxLeft; }
    public void setBboxLeft(Double bboxLeft) { this.bboxLeft = bboxLeft; }
    public Double getBboxTop() { return bboxTop; }
    public void setBboxTop(Double bboxTop) { this.bboxTop = bboxTop; }
    public Double getBboxRight() { return bboxRight; }
    public void setBboxRight(Double bboxRight) { this.bboxRight = bboxRight; }
    public Double getBboxBottom() { return bboxBottom; }
    public void setBboxBottom(Double bboxBottom) { this.bboxBottom = bboxBottom; }
    public Integer getImageWidth() { return imageWidth; }
    public void setImageWidth(Integer imageWidth) { this.imageWidth = imageWidth; }
    public Integer getImageHeight() { return imageHeight; }
    public void setImageHeight(Integer imageHeight) { this.imageHeight = imageHeight; }
    public Boolean getFirstDetection() { return firstDetection; }
    public void setFirstDetection(Boolean firstDetection) { this.firstDetection = firstDetection; }
    public Boolean getMaxConfidenceDetection() { return maxConfidenceDetection; }
    public void setMaxConfidenceDetection(Boolean value) { this.maxConfidenceDetection = value; }
    public Boolean getLastDetection() { return lastDetection; }
    public void setLastDetection(Boolean lastDetection) { this.lastDetection = lastDetection; }
    public String getFirstKeyframePath() { return firstKeyframePath; }
    public void setFirstKeyframePath(String firstKeyframePath) { this.firstKeyframePath = firstKeyframePath; }
    public String getMaxKeyframePath() { return maxKeyframePath; }
    public void setMaxKeyframePath(String maxKeyframePath) { this.maxKeyframePath = maxKeyframePath; }
    public String getLastKeyframePath() { return lastKeyframePath; }
    public void setLastKeyframePath(String lastKeyframePath) { this.lastKeyframePath = lastKeyframePath; }
    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
