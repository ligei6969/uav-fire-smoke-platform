package com.uav.platform.service;

import com.uav.platform.dto.FireIncidentCreateRequest;
import com.uav.platform.dto.FireIncidentEvidenceResponse;
import com.uav.platform.dto.FireIncidentLocationResponse;
import com.uav.platform.dto.FireIncidentResponse;
import com.uav.platform.dto.FireIncidentSummaryResponse;
import com.uav.platform.dto.FireIncidentWaypointResponse;

import java.util.List;

/** 不可变火情事件快照的创建和只读查询入口。 */
public interface FireIncidentService {

    FireIncidentResponse create(FireIncidentCreateRequest request);

    List<FireIncidentSummaryResponse> list();

    FireIncidentResponse get(Long caseId);

    List<FireIncidentEvidenceResponse> getEvidence(Long caseId);

    FireIncidentLocationResponse getLocation(Long caseId);

    List<FireIncidentWaypointResponse> getWaypoints(Long caseId);
}
