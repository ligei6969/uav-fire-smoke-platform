package com.uav.platform.service;

import com.uav.platform.dto.VideoGeolocationResponse;

/** 使用视频检测结果和同步遥测计算烟雾目标位置。 */
public interface VideoGeolocationService {

    VideoGeolocationResponse locate(Long videoId, double videoTimeSec);

    /** 使用明确的分析批次定位，避免视频重分析后事件证据发生漂移。 */
    VideoGeolocationResponse locate(Long videoId, Long attemptId, double videoTimeSec);
}
