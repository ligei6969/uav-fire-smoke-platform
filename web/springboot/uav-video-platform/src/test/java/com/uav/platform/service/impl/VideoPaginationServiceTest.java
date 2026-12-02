package com.uav.platform.service.impl;

import com.baomidou.mybatisplus.core.MybatisConfiguration;
import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.core.metadata.TableInfoHelper;
import com.uav.platform.entity.UavVideo;
import com.uav.platform.mapper.UavVideoMapper;
import com.uav.platform.service.FileStorageService;
import org.apache.ibatis.builder.MapperBuilderAssistant;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class VideoPaginationServiceTest {
    private UavVideoMapper mapper;
    private VideoServiceImpl service;

    @BeforeEach
    void setUp() {
        TableInfoHelper.initTableInfo(new MapperBuilderAssistant(new MybatisConfiguration(), ""), UavVideo.class);
        mapper = mock(UavVideoMapper.class);
        service = new VideoServiceImpl(mapper, mock(FileStorageService.class));
    }

    @Test
    @SuppressWarnings({"unchecked", "rawtypes"})
    void filtersUsingBoundParametersAndPaginatesInDatabaseWithStableOrder() {
        when(mapper.selectCount(any())).thenReturn(27L);
        var video = new UavVideo();
        video.setId(9223372036854775806L);
        video.setTitle("烟雾");
        when(mapper.selectList(any())).thenReturn(List.of(video));

        var result = service.pageVideos(3, 10, "  烟雾  ");

        assertThat(result.total()).isEqualTo(27);
        assertThat(result.page()).isEqualTo(3);
        assertThat(result.pageSize()).isEqualTo(10);
        assertThat(result.items()).hasSize(1);
        assertThat(result.items().getFirst().id()).isEqualTo(video.getId());
        ArgumentCaptor<LambdaQueryWrapper<UavVideo>> query = ArgumentCaptor.forClass(LambdaQueryWrapper.class);
        verify(mapper).selectList(query.capture());
        String sql = query.getValue().getSqlSegment();
        assertThat(sql).contains("title LIKE", "description LIKE", "original_filename LIKE",
                "ORDER BY created_at DESC,id DESC", "LIMIT 10 OFFSET 20");
        assertThat(sql).doesNotContain("烟雾");
        assertThat(query.getValue().getParamNameValuePairs().values()).containsOnly("%烟雾%");
    }

    @Test
    @SuppressWarnings({"unchecked", "rawtypes"})
    void treatsBlankKeywordAsNoFilter() {
        when(mapper.selectCount(any())).thenReturn(1L);
        when(mapper.selectList(any())).thenReturn(List.of());
        service.pageVideos(1, 10, "   ");

        ArgumentCaptor<LambdaQueryWrapper<UavVideo>> query = ArgumentCaptor.forClass(LambdaQueryWrapper.class);
        verify(mapper).selectList(query.capture());
        assertThat(query.getValue().getSqlSegment()).doesNotContain("LIKE");
    }

    @Test
    void returnsEmptyOutOfRangePagesWithoutLoadingAllVideosOrOverflowingOffset() {
        when(mapper.selectCount(any())).thenReturn(27L);
        var result = service.pageVideos(Integer.MAX_VALUE, 100, null);

        assertThat(result.total()).isEqualTo(27);
        assertThat(result.items()).isEmpty();
        verify(mapper, never()).selectList(any());
    }
}
