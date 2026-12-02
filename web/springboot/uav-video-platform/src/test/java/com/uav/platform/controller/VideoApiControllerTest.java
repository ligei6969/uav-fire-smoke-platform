package com.uav.platform.controller;

import com.uav.platform.dto.VideoPageResponse;
import com.uav.platform.dto.VideoResponse;
import com.uav.platform.dto.VideoUploadRequest;
import com.uav.platform.exception.ApiExceptionHandler;
import com.uav.platform.mapper.UavVideoMapper;
import com.uav.platform.service.FileStorageService;
import com.uav.platform.service.VideoService;
import com.uav.platform.service.impl.VideoServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class VideoApiControllerTest {
    private VideoService service;
    private MockMvc mvc;

    @BeforeEach
    void setUp() {
        service = mock(VideoService.class);
        mvc = api(service);
    }

    @Test
    void uploadsMultipartAndReturnsCreatedJsonWithStringId() throws Exception {
        when(service.upload(any(VideoUploadRequest.class))).thenReturn(video());
        var file = new MockMultipartFile("file", "flight.mp4", "video/mp4", new byte[]{1, 2});

        mvc.perform(multipart("/api/videos").file(file)
                        .param("title", "巡检视频").param("description", "测试航线"))
                .andExpect(status().isCreated())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.success").value(true))
                .andExpect(jsonPath("$.data.id").value("9223372036854775806"))
                .andExpect(jsonPath("$.data.title").value("巡检视频"));

        var request = ArgumentCaptor.forClass(VideoUploadRequest.class);
        verify(service).upload(request.capture());
        assertThat(request.getValue().getTitle()).isEqualTo("巡检视频");
        assertThat(request.getValue().getDescription()).isEqualTo("测试航线");
        assertThat(request.getValue().getFile().getOriginalFilename()).isEqualTo("flight.mp4");
    }

    @Test
    void rejectsOversizedFormFieldsBeforeCallingService() throws Exception {
        var file = new MockMultipartFile("file", "flight.mp4", "video/mp4", new byte[]{1});
        mvc.perform(multipart("/api/videos").file(file).param("title", "x".repeat(201)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.success").value(false));
        mvc.perform(multipart("/api/videos").file(file).param("description", "x".repeat(5001)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.success").value(false));
        verifyNoInteractions(service);
    }

    @Test
    void reusesServiceValidationForMissingAndUnsupportedFiles() throws Exception {
        var mapper = mock(UavVideoMapper.class);
        var storage = mock(FileStorageService.class);
        var realApi = api(new VideoServiceImpl(mapper, storage));
        realApi.perform(multipart("/api/videos").param("title", "无文件"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("上传文件不能为空"));
        realApi.perform(multipart("/api/videos").file(
                        new MockMultipartFile("file", "notes.txt", "text/plain", new byte[]{1})))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("只允许上传 MP4 文件"));
        verifyNoInteractions(mapper, storage);
    }

    @Test
    void preservesTheOriginalArrayResponse() throws Exception {
        when(service.listVideos()).thenReturn(List.of(video()));
        mvc.perform(get("/api/videos"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data").isArray())
                .andExpect(jsonPath("$.data[0].id").value("9223372036854775806"));
    }

    @Test
    void exposesPaginationDefaultsAndStringIds() throws Exception {
        when(service.pageVideos(1, 10, null))
                .thenReturn(new VideoPageResponse(List.of(video()), 1, 1, 10));
        mvc.perform(get("/api/videos/page"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items[0].id").value("9223372036854775806"))
                .andExpect(jsonPath("$.data.total").value(1))
                .andExpect(jsonPath("$.data.page").value(1))
                .andExpect(jsonPath("$.data.pageSize").value(10));
        verify(service).pageVideos(1, 10, null);
    }

    @Test
    void passesExplicitPaginationAndKeywordToService() throws Exception {
        when(service.pageVideos(2, 5, "烟雾"))
                .thenReturn(new VideoPageResponse(List.of(), 5, 2, 5));
        mvc.perform(get("/api/videos/page").param("page", "2")
                        .param("pageSize", "5").param("keyword", "烟雾"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items").isEmpty())
                .andExpect(jsonPath("$.data.total").value(5));
        verify(service).pageVideos(2, 5, "烟雾");
    }

    @Test
    void rejectsInvalidPaginationAsJsonWithoutDatabaseAccess() throws Exception {
        var mapper = mock(UavVideoMapper.class);
        var storage = mock(FileStorageService.class);
        var realApi = api(new VideoServiceImpl(mapper, storage));
        for (String page : List.of("0", "-1", "oops", "2147483648")) {
            realApi.perform(get("/api/videos/page").param("page", page))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.success").value(false));
        }
        for (String size : List.of("0", "101")) {
            realApi.perform(get("/api/videos/page").param("pageSize", size))
                    .andExpect(status().isBadRequest());
        }
        realApi.perform(get("/api/videos/page").param("keyword", "x".repeat(201)))
                .andExpect(status().isBadRequest());
        verifyNoInteractions(mapper, storage);
    }

    private MockMvc api(VideoService videoService) {
        return MockMvcBuilders.standaloneSetup(new VideoApiController(videoService))
                .setControllerAdvice(new ApiExceptionHandler()).build();
    }

    private VideoResponse video() {
        return new VideoResponse(9223372036854775806L, "巡检视频", "测试航线", "flight.mp4",
                2L, "video/mp4", "NORMAL", null, null);
    }
}
