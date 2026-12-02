package com.uav.platform.controller;

import com.uav.platform.dto.*;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.mock.web.MockServletContext;
import org.thymeleaf.context.WebContext;
import org.thymeleaf.spring6.SpringTemplateEngine;
import org.thymeleaf.templateresolver.ClassLoaderTemplateResolver;
import org.thymeleaf.web.servlet.JakartaServletWebApplication;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/** Renders real templates without business DB; outputs explicitly synthetic browser fixtures. */
class ReviewWorkspaceTemplateTest {
    private final Path preview = Path.of("target/review-preview");

    private String render(String template, Map<String, Object> data) throws Exception {
        var resolver = new ClassLoaderTemplateResolver();
        resolver.setPrefix("templates/"); resolver.setSuffix(".html"); resolver.setCharacterEncoding("UTF-8");
        var engine = new SpringTemplateEngine(); engine.setTemplateResolver(resolver);
        var servlet = new MockServletContext();
        var exchange = JakartaServletWebApplication.buildApplication(servlet).buildExchange(
                new MockHttpServletRequest(servlet), new MockHttpServletResponse());
        return engine.process(template, new WebContext(exchange, Locale.CHINA, data));
    }

    private FireIncidentResponse incident(long id, boolean located) {
        var now = LocalDateTime.of(2026, 10, 19, 10, 0);
        var evidence = List.of(new FireIncidentEvidenceResponse(10L, 10, 1.0, .85, null,
                true, false, false, null, null, null, "/videos/9?attempt=2&timeSec=1.0"),
                new FireIncidentEvidenceResponse(11L, 50, 5.0, .91, null, false, true, true,
                        null, null, null, "/videos/9?attempt=2&timeSec=5.0"));
        var location = new FireIncidentLocationResponse(20L, "GEOLOCATED", true, true, 1L, now,
                0.0, 0.0, 100.0, 0.0, -45.0, 0.0, .001, .001, 0.0, 100.0, 100.0, 157.0, 20.0, true);
        return new FireIncidentResponse(id, 9L, 2L, "合成演示 · 巡检候选烟雾（非业务数据）", "synthetic.mp4",
                located ? "READY" : "INCOMPLETE", true, 10.0, 600, 60.0, 2, 2.0/600,
                1.0, 5.0, .91, .88, true, located ? List.of() : List.of("TARGET_LOCATION_MISSING"),
                1, "a".repeat(64), now, now, now, evidence, located ? location : null,
                located ? List.of(new FireIncidentWaypointResponse(6L, 1, "simulation", "模拟复查草案",
                        .002, .001, 100.0, null, true)) : List.of(), null);
    }

    @Test
    void realDetailTemplatesKeepSourcesEvidenceFirstAndIndependentReview() throws Exception {
        Files.createDirectories(preview);
        for (long id = 1; id <= 4; id++) {
            String html = render("incidents/detail", Map.of("incident", incident(id, id != 2)));
            assertThat(html).contains("视频 9 · 打开对应批次", "?attempt=2", "timeSec=1.0", "timeSec=5.0",
                    "human-review-base", "tabindex=\"-1\"", "最高分检测", "历史记录，过滤来源未知");
            assertThat(html.indexOf("id=\"frozen-evidence\"")).isLessThan(html.indexOf("id=\"location-context\""));
            assertThat(html.indexOf("id=\"location-context\"")).isLessThan(html.indexOf("id=\"fire-agent-panel\""));
            assertThat(html.indexOf("id=\"fire-agent-panel\"")).isLessThan(html.indexOf("id=\"human-review-panel\""));
            if (id == 2) assertThat(html).doesNotContain("id=\"incident-map\"").contains("没有可显示的目标定位");
            Files.writeString(preview.resolve("case-" + id + ".html"), html);
        }
        try (var css = getClass().getResourceAsStream("/META-INF/resources/webjars/bootstrap/5.3.8/css/bootstrap.min.css")) {
            assertThat(css).isNotNull();
            Files.write(preview.resolve("bootstrap.min.css"), css.readAllBytes());
        }
    }

    @Test
    void listTemplatesDistinguishNoDataEmptyQueueAndHumanStatus() throws Exception {
        var now = LocalDateTime.of(2026, 10, 19, 10, 0);
        var row = new FireIncidentSummaryResponse(1L, 9L, 2L, "合成演示候选", "synthetic.mp4",
                "READY", null, true, List.of(), 1, "a".repeat(64), now, now, now);
        var data = new java.util.HashMap<String, Object>(Map.of("incidents", List.of(row), "view", "pending",
                "reviewStatuses", Map.of(1L, "UNCERTAIN"), "pendingCount", 1, "totalCount", 1));
        String html = render("incidents/list", data);
        assertThat(html).contains("仍不确定", "检测状态未知", "待复核 1", "回看并复核");
        Files.createDirectories(preview); Files.writeString(preview.resolve("index.html"), html);
        data.put("incidents", List.of()); data.put("pendingCount", 0);
        assertThat(render("incidents/list", data)).contains("当前没有待复核事件").doesNotContain("还没有火情事件");
        data.put("totalCount", 0);
        assertThat(render("incidents/list", data)).contains("还没有火情事件").doesNotContain("当前没有待复核事件");
    }
}
