package com.uav.platform.dto;

import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;

/** 明确指定视频和分析批次，禁止服务端隐式选择最新结果。 */
public record FireIncidentCreateRequest(
        @NotNull @Positive Long videoId,
        @NotNull @Positive Long analysisTaskId) {
}
