package com.uav.platform.dto;

import com.uav.platform.entity.FireIncidentLocation;
import tools.jackson.databind.annotation.JsonSerialize;
import tools.jackson.databind.ser.std.ToStringSerializer;

import java.time.LocalDateTime;

/** 冻结的无人机遥测和目标定位。 */
public record FireIncidentLocationResponse(
        @JsonSerialize(using = ToStringSerializer.class) Long id,
        String status,
        boolean detected,
        boolean geolocated,
        Long telemetrySequence,
        LocalDateTime telemetryTimestamp,
        Double droneLatitude,
        Double droneLongitude,
        Double droneAltitudeM,
        Double headingDeg,
        Double gimbalPitchDeg,
        Double speedMps,
        Double targetLatitude,
        Double targetLongitude,
        Double targetAltitudeM,
        Double northOffsetM,
        Double eastOffsetM,
        Double horizontalDistanceM,
        Double referenceErrorM,
        boolean simulation) {

    public static FireIncidentLocationResponse from(FireIncidentLocation location) {
        if (location == null) {
            return null;
        }
        return new FireIncidentLocationResponse(
                location.getId(), location.getStatus(),
                Boolean.TRUE.equals(location.getDetected()),
                Boolean.TRUE.equals(location.getGeolocated()),
                location.getTelemetrySequence(), location.getTelemetryTimestamp(),
                location.getDroneLatitude(), location.getDroneLongitude(),
                location.getDroneAltitudeM(), location.getHeadingDeg(),
                location.getGimbalPitchDeg(), location.getSpeedMps(),
                location.getTargetLatitude(), location.getTargetLongitude(),
                location.getTargetAltitudeM(), location.getNorthOffsetM(),
                location.getEastOffsetM(), location.getHorizontalDistanceM(),
                location.getReferenceErrorM(), Boolean.TRUE.equals(location.getSimulation()));
    }
}
