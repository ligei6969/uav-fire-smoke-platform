package com.uav.platform.service;

import com.uav.platform.dto.IncidentReviewRequest;
import com.uav.platform.exception.BusinessException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.transaction.annotation.Transactional;

import java.sql.ResultSet;
import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class IncidentReviewServiceTest {
    private final JdbcTemplate jdbc = mock(JdbcTemplate.class);
    private final IncidentReviewService service = new IncidentReviewService(jdbc);
    private final List<IncidentReviewService.Review> history = new ArrayList<>();
    private final List<String> writes = new ArrayList<>();

    @BeforeEach
    @SuppressWarnings("unchecked")
    void database() throws Exception {
        when(jdbc.query(anyString(), any(RowMapper.class), eq(1L))).thenAnswer(call -> {
            if (call.<String>getArgument(0).contains("FROM fire_incident_case")) {
                ResultSet rs = mock(ResultSet.class);
                when(rs.getString("snapshot_hash")).thenReturn("a".repeat(64));
                when(rs.getString("status")).thenReturn("READY");
                when(rs.getBoolean("simulation")).thenReturn(true);
                return List.of(call.<RowMapper<?>>getArgument(1).mapRow(rs, 0));
            }
            return List.copyOf(history);
        });
        when(jdbc.update(anyString(), any(Object[].class))).thenAnswer(call -> {
            writes.add(call.getArgument(0));
            history.addFirst(new IncidentReviewService.Review(call.getArgument(1).toString(), "1", "a".repeat(64),
                    call.getArgument(4), call.getArgument(5), call.getArgument(6), call.getArgument(7),
                    call.getArgument(8), call.getArgument(9), "now"));
            return 1;
        });
    }

    private IncidentReviewRequest request(IncidentReviewRequest.Status status, String previous) {
        return new IncidentReviewRequest("a".repeat(64), previous, status, "测试复核人", "测试依据",
                status == IncidentReviewRequest.Status.FALSE_POSITIVE ? "cloud" : null, true);
    }

    @Test
    @SuppressWarnings("unchecked")
    void latestStatusProjectionUsesOneReadWithoutTouchingSnapshots() throws Exception {
        when(jdbc.query(contains("SELECT r.case_id,r.status"), any(RowMapper.class))).thenAnswer(call -> {
            ResultSet rs = mock(ResultSet.class);
            when(rs.getLong("case_id")).thenReturn(9L);
            when(rs.getString("status")).thenReturn("UNCERTAIN");
            return List.of(call.<RowMapper<?>>getArgument(1).mapRow(rs, 0));
        });
        assertThat(service.latestStatuses()).containsEntry(9L, "UNCERTAIN");
        verify(jdbc).query(contains("MAX(id)"), any(RowMapper.class));
        verifyNoMoreInteractions(jdbc);
        assertThat(writes).isEmpty();
    }

    @Test
    void pendingByDefaultAndAllDecisionsAreAppendOnly() {
        assertThat(service.get(1).status()).isEqualTo("PENDING_REVIEW");
        String previous = null;
        for (var status : IncidentReviewRequest.Status.values()) {
            var state = service.append(1, request(status, previous));
            assertThat(state.status()).isEqualTo(status.name());
            assertThat(state.history().getFirst().previousReviewId()).isEqualTo(previous);
            assertThat(state.history().getFirst().simulation()).isTrue();
            previous = state.latestReviewId();
        }
        assertThat(history).hasSize(3);
        assertThat(writes).allMatch(sql -> sql.stripLeading().startsWith("INSERT INTO fire_incident_review"));
    }

    @Test
    void staleSubmissionCannotOverwriteDecision() {
        service.append(1, request(IncidentReviewRequest.Status.CONFIRMED, null));
        assertThatThrownBy(() -> service.append(1, request(IncidentReviewRequest.Status.FALSE_POSITIVE, null)))
                .isInstanceOf(BusinessException.class).hasMessageContaining("状态已变化");
        assertThat(writes).hasSize(1);
    }

    @Test
    void wrongSnapshotOrMissingHumanConfirmationDoesNotWrite() {
        var wrong = new IncidentReviewRequest("b".repeat(64), null, IncidentReviewRequest.Status.CONFIRMED,
                "测试", "依据", null, true);
        assertThatThrownBy(() -> service.append(1, wrong)).isInstanceOf(BusinessException.class);
        var notHuman = new IncidentReviewRequest("a".repeat(64), null, IncidentReviewRequest.Status.CONFIRMED,
                "测试", "依据", null, false);
        assertThatThrownBy(() -> service.append(1, notHuman)).isInstanceOf(BusinessException.class);
        assertThat(writes).isEmpty();
    }

    @Test
    void missingEventAndInvalidReasonAreRejected() {
        assertThatThrownBy(() -> service.get(999)).isInstanceOf(BusinessException.class);
        var wrong = new IncidentReviewRequest("a".repeat(64), null, IncidentReviewRequest.Status.CONFIRMED,
                "测试", "依据", "cloud", true);
        assertThatThrownBy(() -> service.append(1, wrong)).isInstanceOf(BusinessException.class);
        assertThat(writes).isEmpty();
    }

    @Test
    void concurrencyUsesTransactionalCaseLock() throws Exception {
        assertThat(IncidentReviewService.class.getMethod("append", long.class, IncidentReviewRequest.class)
                .isAnnotationPresent(Transactional.class)).isTrue();
        service.append(1, request(IncidentReviewRequest.Status.UNCERTAIN, null));
        verify(jdbc).query(contains("FOR UPDATE"), any(RowMapper.class), eq(1L));
    }
}
