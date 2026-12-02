package com.uav.platform.service;

import com.baomidou.mybatisplus.core.toolkit.IdWorker;
import com.uav.platform.dto.FireIncidentResponse;
import com.uav.platform.exception.BusinessException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.List;
import java.util.Set;

/** MySQL owns durable agent results; immutable incident tables are never updated. */
@Repository
public class FireAgentRunStore {
    private static final Set<String> TERMINAL = Set.of("COMPLETED", "PARTIAL_COMPLETED", "FAILED", "NEEDS_HUMAN_REVIEW");
    private final JdbcTemplate jdbc;
    private final ObjectMapper json;

    public record Run(String id, String caseId, String analysisTaskId, int snapshotVersion,
                      String snapshotHash, String status, JsonNode trace,
                      String createdAt, String completedAt) {}

    public FireAgentRunStore(JdbcTemplate jdbc, ObjectMapper json) {
        this.jdbc = jdbc;
        this.json = json;
    }

    private RowMapper<Run> mapper() {
        return (rs, index) -> new Run(rs.getString("id"), rs.getString("case_id"),
                rs.getString("analysis_task_id"), rs.getInt("snapshot_version"),
                rs.getString("snapshot_hash"), rs.getString("status"),
                rs.getString("trace_json") == null ? null : json.readTree(rs.getString("trace_json")),
                rs.getString("created_at"), rs.getString("completed_at"));
    }

    public long create(FireIncidentResponse incident) {
        if (!Set.of("READY", "INCOMPLETE").contains(incident.status())) {
            throw new BusinessException("事件尚未冻结，无法分析");
        }
        long id = IdWorker.getId();
        jdbc.update("""
                INSERT INTO fire_agent_run
                (id,case_id,analysis_task_id,snapshot_version,snapshot_hash,agent_name,status,
                 model_provider,model_name,prompt_version)
                VALUES (?,?,?,?,?,'IncidentAnalysisAgent','PENDING','pending','pending','incident-v0.9.1')
                """, id, incident.id(), incident.analysisTaskId(), incident.snapshotVersion(), incident.snapshotHash());
        return id;
    }

    public Run get(long caseId, long runId) {
        List<Run> rows = jdbc.query("SELECT * FROM fire_agent_run WHERE case_id=? AND id=?", mapper(), caseId, runId);
        if (rows.isEmpty()) throw new BusinessException(HttpStatus.NOT_FOUND, "分析运行不存在");
        return rows.getFirst();
    }

    public List<Run> list(long caseId) {
        return jdbc.query("SELECT * FROM fire_agent_run WHERE case_id=? ORDER BY created_at DESC,id DESC LIMIT 100", mapper(), caseId);
    }

    @Transactional
    public void complete(long caseId, long runId, JsonNode trace) {
        Run run = get(caseId, runId);
        validateIdentity(run, trace);
        String status = trace.path("status").asText();
        if (!TERMINAL.contains(status)) throw new BusinessException("Agent 返回非法结束状态");
        if (!trace.path("tool_calls").isArray() || trace.path("tool_calls").size() > 100) {
            throw new BusinessException("Agent 工具轨迹无效");
        }
        int changed = jdbc.update("""
                UPDATE fire_agent_run SET status=?,model_provider=?,model_name=?,prompt_version=?,
                input_json=?,output_json=?,trace_json=?,latency_ms=?,input_tokens=?,output_tokens=?,
                error_message=?,completed_at=CURRENT_TIMESTAMP(6)
                WHERE case_id=? AND id=? AND status='PENDING'
                """, status, trace.path("model_provider").asText(), trace.path("model_name").asText(),
                trace.path("prompt_version").asText(), jsonField(trace, "input_json"),
                jsonField(trace, "output_json"), trace.toString(), trace.path("latency_ms").asLong(0),
                nullableLong(trace, "input_tokens"), nullableLong(trace, "output_tokens"),
                trace.path("error_message").isNull() ? null : trace.path("error_message").asText(), caseId, runId);
        if (changed != 1) throw new BusinessException(HttpStatus.CONFLICT, "已结束的分析不能覆盖");
        for (JsonNode call : trace.path("tool_calls")) {
            jdbc.update("""
                    INSERT INTO fire_agent_tool_call
                    (id,run_id,tool_name,arguments_json,result_json,status,latency_ms,error_message)
                    VALUES (?,?,?,?,?,?,?,?)
                    """, IdWorker.getId(), runId, call.path("tool_name").asText(),
                    call.path("arguments_json").toString(), jsonField(call, "result_json"),
                    call.path("status").asText(), call.path("latency_ms").asLong(0),
                    call.path("error_message").isNull() ? null : call.path("error_message").asText());
        }
    }

    public static void validateIdentity(Run run, JsonNode trace) {
        if (!run.id().equals(trace.path("run_id").asText()) ||
                !run.caseId().equals(trace.path("case_id").asText()) ||
                !run.analysisTaskId().equals(trace.path("analysis_task_id").asText()) ||
                !run.snapshotHash().equals(trace.path("snapshot_hash").asText()) ||
                run.snapshotVersion() != trace.path("snapshot_version").asInt(-1)) {
            throw new BusinessException("Agent 返回的事件身份与冻结快照不一致");
        }
    }

    public void fail(long caseId, long runId, String code) {
        // Caller supplies a fixed error code, never an upstream response or exception message.
        if (!code.matches("[A-Z_]{1,80}")) throw new IllegalArgumentException("Invalid error code");
        jdbc.update("""
                UPDATE fire_agent_run SET status='FAILED',error_message=?,completed_at=CURRENT_TIMESTAMP(6)
                WHERE case_id=? AND id=? AND status='PENDING'
                """, code, caseId, runId);
    }

    public int recoverInterrupted() {
        return jdbc.update("""
                UPDATE fire_agent_run SET status='FAILED',error_message='SERVICE_RESTARTED',
                completed_at=CURRENT_TIMESTAMP(6) WHERE status='PENDING'
                """);
    }

    private static String jsonField(JsonNode node, String field) {
        return node.path(field).isMissingNode() || node.path(field).isNull() ? null : node.path(field).toString();
    }

    private static Long nullableLong(JsonNode node, String field) {
        return node.path(field).isNumber() ? node.path(field).asLong() : null;
    }
}
