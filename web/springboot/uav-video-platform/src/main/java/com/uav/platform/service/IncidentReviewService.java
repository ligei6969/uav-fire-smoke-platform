package com.uav.platform.service;

import com.baomidou.mybatisplus.core.toolkit.IdWorker;
import com.uav.platform.dto.IncidentReviewRequest;
import com.uav.platform.exception.BusinessException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Collectors;

/** Append-only local human review. Never updates incident snapshots or AI history. */
@Service
public class IncidentReviewService {
    private final JdbcTemplate jdbc;

    public record Review(String id, String caseId, String snapshotHash, String previousReviewId,
                         String status, String reviewer, String note, String falsePositiveReason,
                         boolean simulation, String createdAt) {}
    public record ReviewState(String status, String latestReviewId, List<Review> history) {}
    private record Frozen(String hash, String status, boolean simulation) {}

    public IncidentReviewService(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    private final RowMapper<Review> mapper = (rs, index) -> new Review(
            rs.getString("id"), rs.getString("case_id"), rs.getString("snapshot_hash"),
            rs.getString("previous_review_id"), rs.getString("status"), rs.getString("reviewer"),
            rs.getString("note"), rs.getString("false_positive_reason"), rs.getBoolean("simulation"),
            rs.getString("created_at"));

    private Frozen frozen(long caseId, boolean lock) {
        var rows = jdbc.query("SELECT snapshot_hash,status,simulation FROM fire_incident_case WHERE id=?"
                        + (lock ? " FOR UPDATE" : ""),
                (rs, index) -> new Frozen(rs.getString("snapshot_hash"), rs.getString("status"),
                        rs.getBoolean("simulation")), caseId);
        if (rows.isEmpty()) throw new BusinessException(HttpStatus.NOT_FOUND, "事件不存在");
        return rows.getFirst();
    }

    public ReviewState get(long caseId) {
        frozen(caseId, false);
        return state(caseId);
    }

    /** Latest human status in one read, separate from immutable incident data. */
    public Map<Long, String> latestStatuses() {
        return jdbc.query("""
                SELECT r.case_id,r.status FROM fire_incident_review r
                JOIN (SELECT case_id,MAX(id) id FROM fire_incident_review GROUP BY case_id) latest
                ON latest.id=r.id
                """, (rs, index) -> Map.entry(rs.getLong("case_id"), rs.getString("status")))
                .stream().collect(Collectors.toUnmodifiableMap(Map.Entry::getKey, Map.Entry::getValue));
    }

    private ReviewState state(long caseId) {
        var rows = jdbc.query("SELECT * FROM fire_incident_review WHERE case_id=? ORDER BY id DESC LIMIT 100",
                mapper, caseId);
        return new ReviewState(rows.isEmpty() ? "PENDING_REVIEW" : rows.getFirst().status(),
                rows.isEmpty() ? null : rows.getFirst().id(), rows);
    }

    @Transactional
    public ReviewState append(long caseId, IncidentReviewRequest request) {
        if (!request.humanConfirmed() || request.status() == null
                || request.reviewer() == null || request.reviewer().isBlank() || request.reviewer().length() > 80
                || request.note() == null || request.note().isBlank() || request.note().length() > 1000) {
            throw new BusinessException(HttpStatus.BAD_REQUEST, "请由人工明确选择结论并填写复核人和依据");
        }
        if (request.falsePositiveReason() != null && (request.status() != IncidentReviewRequest.Status.FALSE_POSITIVE
                || !Set.of("cloud", "fog", "reflection", "building", "vegetation", "unknown").contains(request.falsePositiveReason()))) {
            throw new BusinessException(HttpStatus.BAD_REQUEST, "误报原因仅能用于误报结论");
        }
        Frozen incident = frozen(caseId, true); // serialize reviews, including the first one
        if (!Set.of("READY", "INCOMPLETE").contains(incident.status())
                || !Objects.equals(incident.hash(), request.snapshotHash())) {
            throw new BusinessException(HttpStatus.CONFLICT, "事件尚未冻结或快照不匹配，请刷新后复核");
        }
        ReviewState before = state(caseId);
        if (!Objects.equals(before.latestReviewId(), request.expectedReviewId())) {
            throw new BusinessException(HttpStatus.CONFLICT, "复核状态已变化，请重新读取后再提交");
        }
        int changed = jdbc.update("""
                INSERT INTO fire_incident_review
                (id,case_id,snapshot_hash,previous_review_id,status,reviewer,note,false_positive_reason,simulation)
                VALUES (?,?,?,?,?,?,?,?,?)
                """, IdWorker.getId(), caseId, incident.hash(), before.latestReviewId(), request.status().name(),
                request.reviewer().trim(), request.note().trim(), request.falsePositiveReason(), incident.simulation());
        if (changed != 1) throw new BusinessException(HttpStatus.INTERNAL_SERVER_ERROR, "复核记录保存失败");
        return state(caseId);
    }
}
