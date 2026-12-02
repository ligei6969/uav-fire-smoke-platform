package com.uav.platform.entity;

import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;

import java.time.LocalDateTime;

/** 火情事件创建时的无人机遥测与目标定位快照。 */
@TableName("fire_incident_location")
public class FireIncidentLocation {

    @TableId
    private Long id;
    private Long caseId;
    private String status;
    private Boolean detected;
    private Boolean geolocated;
    private Long telemetrySequence;
    private LocalDateTime telemetryTimestamp;
    private Double droneLatitude;
    private Double droneLongitude;
    private Double droneAltitudeM;
    private Double headingDeg;
    private Double gimbalPitchDeg;
    private Double speedMps;
    private Double targetLatitude;
    private Double targetLongitude;
    private Double targetAltitudeM;
    private Double northOffsetM;
    private Double eastOffsetM;
    private Double horizontalDistanceM;
    private Double referenceErrorM;
    private Boolean simulation;
    private LocalDateTime createdAt;

    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public Long getCaseId() { return caseId; }
    public void setCaseId(Long caseId) { this.caseId = caseId; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public Boolean getDetected() { return detected; }
    public void setDetected(Boolean detected) { this.detected = detected; }
    public Boolean getGeolocated() { return geolocated; }
    public void setGeolocated(Boolean geolocated) { this.geolocated = geolocated; }
    public Long getTelemetrySequence() { return telemetrySequence; }
    public void setTelemetrySequence(Long telemetrySequence) { this.telemetrySequence = telemetrySequence; }
    public LocalDateTime getTelemetryTimestamp() { return telemetryTimestamp; }
    public void setTelemetryTimestamp(LocalDateTime telemetryTimestamp) { this.telemetryTimestamp = telemetryTimestamp; }
    public Double getDroneLatitude() { return droneLatitude; }
    public void setDroneLatitude(Double droneLatitude) { this.droneLatitude = droneLatitude; }
    public Double getDroneLongitude() { return droneLongitude; }
    public void setDroneLongitude(Double droneLongitude) { this.droneLongitude = droneLongitude; }
    public Double getDroneAltitudeM() { return droneAltitudeM; }
    public void setDroneAltitudeM(Double droneAltitudeM) { this.droneAltitudeM = droneAltitudeM; }
    public Double getHeadingDeg() { return headingDeg; }
    public void setHeadingDeg(Double headingDeg) { this.headingDeg = headingDeg; }
    public Double getGimbalPitchDeg() { return gimbalPitchDeg; }
    public void setGimbalPitchDeg(Double gimbalPitchDeg) { this.gimbalPitchDeg = gimbalPitchDeg; }
    public Double getSpeedMps() { return speedMps; }
    public void setSpeedMps(Double speedMps) { this.speedMps = speedMps; }
    public Double getTargetLatitude() { return targetLatitude; }
    public void setTargetLatitude(Double targetLatitude) { this.targetLatitude = targetLatitude; }
    public Double getTargetLongitude() { return targetLongitude; }
    public void setTargetLongitude(Double targetLongitude) { this.targetLongitude = targetLongitude; }
    public Double getTargetAltitudeM() { return targetAltitudeM; }
    public void setTargetAltitudeM(Double targetAltitudeM) { this.targetAltitudeM = targetAltitudeM; }
    public Double getNorthOffsetM() { return northOffsetM; }
    public void setNorthOffsetM(Double northOffsetM) { this.northOffsetM = northOffsetM; }
    public Double getEastOffsetM() { return eastOffsetM; }
    public void setEastOffsetM(Double eastOffsetM) { this.eastOffsetM = eastOffsetM; }
    public Double getHorizontalDistanceM() { return horizontalDistanceM; }
    public void setHorizontalDistanceM(Double horizontalDistanceM) { this.horizontalDistanceM = horizontalDistanceM; }
    public Double getReferenceErrorM() { return referenceErrorM; }
    public void setReferenceErrorM(Double referenceErrorM) { this.referenceErrorM = referenceErrorM; }
    public Boolean getSimulation() { return simulation; }
    public void setSimulation(Boolean simulation) { this.simulation = simulation; }
    public LocalDateTime getCreatedAt() { return createdAt; }
    public void setCreatedAt(LocalDateTime createdAt) { this.createdAt = createdAt; }
}
