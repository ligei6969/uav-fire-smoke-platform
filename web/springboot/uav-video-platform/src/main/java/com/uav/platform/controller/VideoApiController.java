package com.uav.platform.controller;

import com.uav.platform.common.Result;
import com.uav.platform.dto.VideoPageResponse;
import com.uav.platform.dto.VideoResponse;
import com.uav.platform.dto.VideoUploadRequest;
import com.uav.platform.service.VideoService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ModelAttribute;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * 视频管理 REST API。
 *
 * <p>@RestController 会把返回的 Java 对象序列化成 JSON，而不是寻找 HTML 模板。</p>
 */
@RestController
@RequestMapping("/api/videos")
public class VideoApiController {

    private final VideoService videoService;

    public VideoApiController(VideoService videoService) {
        this.videoService = videoService;
    }

    /** GET /api/videos：查询全部未删除视频。 */
    @GetMapping
    public Result<List<VideoResponse>> list() {
        return Result.success(videoService.listVideos());
    }

    /** GET /api/videos/page：关键词筛选与数据库分页。 */
    @GetMapping("/page")
    public Result<VideoPageResponse> page(
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "10") int pageSize,
            @RequestParam(required = false) String keyword) {
        return Result.success(videoService.pageVideos(page, pageSize, keyword));
    }

    /** POST /api/videos：接收 multipart 上传并返回 JSON，不进行页面跳转。 */
    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<Result<VideoResponse>> upload(
            @Valid @ModelAttribute VideoUploadRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(Result.success("视频上传成功", videoService.upload(request)));
    }

    /** GET /api/videos/{id}：查询一个视频。 */
    @GetMapping("/{id}")
    public Result<VideoResponse> detail(@PathVariable Long id) {
        return Result.success(videoService.getVideo(id));
    }

    /** DELETE /api/videos/{id}：通过 API 删除视频。 */
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        videoService.delete(id);
        return Result.success("视频及本地文件已删除", null);
    }
}
