package com.uav.platform.service;

import com.uav.platform.client.SmokeAnalysisClient.RemoteArtifact;
import com.uav.platform.dto.VideoAnalysisResponse;

/** 视频分析业务接口，连接本地视频记录、FastAPI 任务和分析结果。 */
public interface VideoAnalysisService {

    /** 为从未分析过的视频创建任务。 */
    VideoAnalysisResponse start(Long videoId);

    /** 查询最新分析记录，活动任务会同时向 FastAPI 同步状态。 */
    VideoAnalysisResponse getLatest(Long videoId);

    /** 查询视频的指定分析批次，事件快照不得隐式改读最新批次。 */
    VideoAnalysisResponse getAttempt(Long videoId, Long attemptId);

    /** 为最近一次失败任务创建新的分析尝试。 */
    VideoAnalysisResponse retry(Long videoId);

    /** Explicitly reanalyze a completed batch; stale or active requests are rejected. */
    VideoAnalysisResponse reanalyze(Long videoId, Long expectedAttempt);

    /** 从 FastAPI 打开分析产物的数据流。 */
    RemoteArtifact loadArtifact(
            Long videoId,
            String artifactType,
            String rangeHeader);

    /** 从指定分析批次打开产物，用于复现冻结事件。 */
    RemoteArtifact loadArtifact(
            Long videoId,
            Long attemptId,
            String artifactType,
            String rangeHeader);
}
