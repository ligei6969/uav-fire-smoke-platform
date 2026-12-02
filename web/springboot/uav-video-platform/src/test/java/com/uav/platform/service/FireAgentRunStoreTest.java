package com.uav.platform.service;

import com.uav.platform.exception.BusinessException;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

class FireAgentRunStoreTest {
    private final JsonMapper json = JsonMapper.builder().build();

    @Test
    void rejectsCrossCaseBatchAndHashResults() {
        var run = new FireAgentRunStore.Run("1", "2", "3", 1, "a".repeat(64), "PENDING", null, "now", null);
        var trace = json.createObjectNode().put("run_id", "1").put("case_id", "2")
                .put("analysis_task_id", "3").put("snapshot_version", 1).put("snapshot_hash", "a".repeat(64));
        assertThatCode(() -> FireAgentRunStore.validateIdentity(run, trace)).doesNotThrowAnyException();
        for (String field : new String[]{"run_id", "case_id", "analysis_task_id", "snapshot_hash"}) {
            var invalid = trace.deepCopy().put(field, "999");
            assertThatThrownBy(() -> FireAgentRunStore.validateIdentity(run, invalid)).isInstanceOf(BusinessException.class);
        }
        var invalid = trace.deepCopy().put("snapshot_version", 2);
        assertThatThrownBy(() -> FireAgentRunStore.validateIdentity(run, invalid)).isInstanceOf(BusinessException.class);
    }

    @Test
    void rejectsRawExceptionMessagesBeforeWriting() {
        JdbcTemplate jdbc = mock(JdbcTemplate.class);
        var store = new FireAgentRunStore(jdbc, json);
        assertThatThrownBy(() -> store.fail(2, 1, "Authorization: secret"))
                .isInstanceOf(IllegalArgumentException.class);
        verifyNoInteractions(jdbc);
    }

    @Test
    void preservesUnknownTokenCountsAndLargeIdentifiersInApiContract() {
        var run = new FireAgentRunStore.Run("2098790474645880833", "2", "3", 1,
                "a".repeat(64), "PENDING", null, "now", null);
        var value = json.readTree(json.writeValueAsString(run));
        assertThat(value.path("id").isString()).isTrue();
        assertThat(value.path("trace").isNull()).isTrue();
    }
}
