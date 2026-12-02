package com.uav.platform.dto;

import java.util.List;

/** 视频分页结果；页码从 1 开始，业务 ID 沿用 VideoResponse 的字符串序列化。 */
public record VideoPageResponse(List<VideoResponse> items, long total, int page, int pageSize) {
}
