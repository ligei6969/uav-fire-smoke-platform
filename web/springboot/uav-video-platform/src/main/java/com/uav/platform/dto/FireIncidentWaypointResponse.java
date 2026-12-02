package com.uav.platform.dto;

import com.uav.platform.entity.FireIncidentWaypoint;
import tools.jackson.databind.annotation.JsonSerialize;
import tools.jackson.databind.ser.std.ToStringSerializer;

/** 冻结的复查航点，只是建议草案，不代表已向无人机下发。 */
public record FireIncidentWaypointResponse(
        @JsonSerialize(using = ToStringSerializer.class) Long id,
        int sequenceNo,
        String sourceId,
        String label,
        double latitude,
        double longitude,
        Double altitudeM,
        Double confidence,
        boolean simulation) {

    public static FireIncidentWaypointResponse from(FireIncidentWaypoint waypoint) {
        return new FireIncidentWaypointResponse(
                waypoint.getId(), waypoint.getSequenceNo(), waypoint.getSourceId(),
                waypoint.getLabel(), waypoint.getLatitude(), waypoint.getLongitude(),
                waypoint.getAltitudeM(), waypoint.getConfidence(),
                Boolean.TRUE.equals(waypoint.getSimulation()));
    }
}
