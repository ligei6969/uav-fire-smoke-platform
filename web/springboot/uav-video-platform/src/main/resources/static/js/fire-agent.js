(() => {
    "use strict";
    const root = document.getElementById("incident-detail");
    const panel = document.getElementById("fire-agent-panel");
    if (!root || !panel) return;
    const start = document.getElementById("fire-agent-start");
    const status = document.getElementById("fire-agent-status");
    const history = document.getElementById("fire-agent-history");
    const error = document.getElementById("fire-agent-error");
    const result = document.getElementById("fire-agent-result");
    const endpoint = `/api/fire-incidents/${root.dataset.caseId}/agent-runs`;
    const states = {PENDING: "正在分析", COMPLETED: "分析完成", PARTIAL_COMPLETED: "部分完成 · 请查看缺失项",
        FAILED: "分析失败，可重试", NEEDS_HUMAN_REVIEW: "需要人工复核"};
    const priorities = {LOW: "低", MEDIUM: "中", HIGH: "高", HUMAN_REVIEW: "待人工判断"};
    let timer = null;
    let generation = 0;
    let stream = null;

    function stopStream() { if (stream) { stream.close(); stream = null; } }
    function followRun(id, ticket) {
        if (!window.EventSource) { timer = setTimeout(() => loadRun(id, false), 1500); return; }
        stream = new EventSource(`${endpoint}/${id}/stream`);
        stream.addEventListener("run", event => {
            if (ticket !== generation) return;
            try {
                const run = JSON.parse(event.data);
                if (run.id !== id || run.caseId !== root.dataset.caseId) throw new Error("分析事件不匹配");
                render(run);
                if (run.status !== "PENDING") stopStream();
            } catch (err) { stopStream(); timer = setTimeout(() => loadRun(id, false), 1500); }
        });
        stream.onerror = () => {
            if (ticket !== generation) return;
            stopStream();
            // Fall back to durable GET without repeatedly opening a failing SSE connection.
            timer = setTimeout(() => loadRun(id, false), 1500);
        };
    }

    async function request(url, options = {}) {
        const response = await fetch(url, {...options, headers: {Accept: "application/json", ...options.headers}});
        const payload = await response.json().catch(() => null);
        if (!response.ok || !payload?.success) throw new Error(payload?.message || `请求失败（${response.status}）`);
        return payload.data;
    }
    function showError(message) { error.textContent = message; error.hidden = false; }
    function text(tag, content, className) {
        const node = document.createElement(tag);
        node.textContent = content;
        if (className) node.className = className;
        return node;
    }
    function section(title, values, container = result) {
        container.append(text("h3", title, "h6 mt-3"));
        const list = document.createElement("ul");
        for (const item of values || []) list.append(text("li", item));
        if (!list.children.length) list.append(text("li", "无"));
        container.append(list);
    }
    function render(run) {
        status.textContent = states[run.status] || run.status;
        const option = Array.from(history.options).find(item => item.value === run.id);
        if (option) option.textContent = `${run.createdAt} · ${states[run.status] || run.status}`;
        start.disabled = run.status === "PENDING";
        result.replaceChildren();
        const trace = run.trace;
        const output = trace?.output_json;
        result.hidden = !output;
        if (run.status === "FAILED") showError("本次分析未完成，请确认 Agent 服务已启动后重试。");
        if (!output) return;
        const facts = trace.input_json?.summary?.fact_snapshot;
        const validation = trace.validation_result?.status;
        result.append(text("p", trace.degraded ? `模型未采用（${trace.error_message}），以下为规则报告。` :
            trace.cache_hit ? "复用此前已校验报告，本次未调用模型。" :
            trace.model_provider === "rules" || validation === "NOT_CALLED" ? "规则报告 · 后端事实整理，未调用大模型。" :
            "模型辅助报告 · 核心事实由后端提供，仍需人工复核。",
            trace.degraded ? "alert alert-warning" : "small text-secondary"));
        if (validation) result.append(text("p", `输出校验：${({ACCEPTED: "通过", REUSED: "复用已校验结果",
            REJECTED: "未通过，已回退规则", NO_MODEL_OUTPUT: "未取得模型输出", NOT_CALLED: "未调用模型"})[validation] || validation}`,
            "small text-secondary"));
        if (!facts) result.append(text("p", "这是旧版分析记录。点击“开始分析”生成可信证据链报告；旧记录不会被覆盖。", "alert alert-info"));
        result.append(text("span", output.simulation ? "模拟数据" : "冻结事件数据", "badge text-bg-info me-2"));
        result.append(text("span", `复查优先级：${priorities[output.priority] || "待人工判断"}`, "badge text-bg-secondary"));
        if (trace.cache_hit && /^[1-9]\d*$/.test(trace.cache_source_run_id || "")) {
            const source = text("button", "查看来源运行中的模型解释", "btn btn-sm btn-outline-secondary mt-2");
            source.type = "button";
            source.addEventListener("click", () => { history.value = trace.cache_source_run_id; loadRun(trace.cache_source_run_id); });
            result.append(text("p", `复用来源运行 ${trace.cache_source_run_id}，解释原文保存在该运行中。`, "small text-secondary mt-2"), source);
        }
        if (!facts) result.append(text("p", output.incident_summary, "mt-3"));
        result.append(text("p", output.suspected_fire_assessment, "mt-3"));
        if (facts) {
            const fullFacts = document.createElement("details");
            fullFacts.append(text("summary", "展开后端完整摘要与检测统计"));
            fullFacts.append(text("p", output.incident_summary));
            const s = facts.detection_statistics;
            const value = n => n == null ? "未知" : typeof n === "number" ? Number(n.toFixed(4)).toString() : String(n);
            section("后端检测事实（不是火灾概率）", [
                s.non_evidence_frames == null
                    ? `历史记录：分析 ${value(s.analyzed_frames)} 帧 / 检出 ${value(s.positive_frames)} 帧 / 未检出 ${value(s.negative_frames)} 帧`
                    : `分析 ${value(s.analyzed_frames)} 帧 / 有效证据 ${value(s.positive_frames)} 帧 / 非有效证据 ${value(s.non_evidence_frames)} 帧`,
                `原始候选 ${value(s.raw_detection_frames)} 帧 / 被过滤 ${value(s.suppressed_frames)} 帧 / 未检出原始候选 ${value(s.negative_frames)} 帧`,
                `阳性比例 ${value(s.positive_ratio)}；最长连续检出 ${value(s.longest_positive_sequence)} 帧`,
                `首检 ${value(s.first_detection_time)} 秒 / 末检 ${value(s.last_detection_time)} 秒；跨度不是连续时长`,
                `最高检测分数 ${value(s.max_confidence)} / 平均分 ${value(s.mean_confidence)}（${s.confidence_basis === "ACCEPTED_ALL_BOXES" ? "有效证据内全部框" : "历史统计来源未知"}）；过滤版本 ${s.filter_version || "未知"}`,
                `证据强度 ${facts.evidence_strength}（最强候选）；图像质量 UNKNOWN；逐帧覆盖${s.coverage_complete ? "已核对" : "未核实"}`,
                `遥测来源 ${facts.telemetry_source} / 定位 ${facts.location_verification}；航点草案 ${facts.waypoints.length} 个，任务未下发`,
                "AI 状态：候选事件 / 已分析；当前人工结论见下方独立“人工复核”，不回写本报告。"
            ], fullFacts);
            const details = document.createElement("details");
            details.append(text("summary", `候选片段 ${facts.candidate_count} 个（本报告展示 ${facts.event_candidates.length} 个）`));
            const list = document.createElement("ul");
            for (const candidate of facts.event_candidates) {
                list.append(text("li", `${candidate.candidate_id}：${value(candidate.first_detection_time)}–${value(candidate.last_detection_time)} 秒；`
                    + `检出 ${value(candidate.positive_frames)} / 窗口 ${value(candidate.analyzed_frames)} 帧；`
                    + `最长连续 ${value(candidate.longest_positive_sequence)} 帧；${candidate.evidence_reliability.evidence_strength}；`
                    + candidate.evidence_reliability.reasons.join(" ")));
            }
            details.append(list); fullFacts.append(details);
            if (output.location_summary) fullFacts.append(text("p", output.location_summary));
            result.append(fullFacts);
        }
        if (!facts && output.location_summary) result.append(text("p", output.location_summary));
        const basis = document.createElement("details");
        basis.append(text("summary", "展开后端证据依据"));
        section("后端证据依据", output.evidence_reasoning, basis);
        result.append(basis);
        const links = document.createElement("div");
        const evidence = trace.input_json?.evidence || [];
        for (const id of output.evidence_ids || []) {
            const item = evidence.find(e => e.id === id);
            // Only permit a video page in this origin, never a model-provided URL.
            if (!item?.videoEvidenceUrl || !/^\/videos\/\d+\?attempt=\d+&timeSec=[\d.]+$/.test(item.videoEvidenceUrl)) continue;
            const link = text("a", `证据 ${id} · ${item.videoTimeSec.toFixed(2)} 秒`, "btn btn-sm btn-outline-primary me-2 mb-2");
            link.href = item.videoEvidenceUrl;
            links.append(link);
        }
        result.append(links);
        const interpretation = trace.model_interpretation;
        if (validation === "ACCEPTED" && !trace.degraded && interpretation) {
            result.append(text("h3", "模型解释（不是现场事实）", "h6 mt-3"));
            result.append(text("p", interpretation.interpretation_summary));
            section("模型的证据解读", (interpretation.evidence_explanations || []).map(item =>
                `证据 ${item.evidence_id}：${item.explanation}`));
        } else if (validation === "REJECTED" && interpretation) {
            const audit = document.createElement("details");
            audit.append(text("summary", "查看未采纳的模型原文（仅供审计，不作为操作依据）"));
            audit.append(text("pre", JSON.stringify(interpretation, null, 2), "small text-wrap text-break"));
            result.append(audit);
        }
        section("建议动作", output.recommended_actions);
        section("不确定性", output.uncertainties);
        section("缺失数据", output.missing_data);
        const safety = document.createElement("details");
        safety.append(text("summary", "查看使用边界与安全说明"));
        section("使用说明", output.safety_notes, safety);
        result.append(safety);
        const tokens = trace.input_tokens == null ? "未统计" : `${trace.input_tokens} 输入 / ${trace.output_tokens ?? "未统计"} 输出`;
        result.append(text("p", `${trace.model_provider} · ${trace.model_name} · ${trace.prompt_version} · ${trace.latency_ms} ms · Token ${tokens}`, "small text-secondary"));
        result.append(text("p", `运行 ${run.id} · ${run.completedAt || ""}`, "small text-secondary"));
    }
    async function loadRun(id, useStream = true) {
        clearTimeout(timer);
        stopStream();
        const ticket = ++generation;
        error.hidden = true;
        try {
            const run = await request(`${endpoint}/${id}`);
            if (ticket !== generation) return;
            render(run);
            if (run.status === "PENDING") {
                if (useStream) followRun(id, ticket);
                else timer = setTimeout(() => loadRun(id, false), 1500);
            }
        } catch (err) {
            if (ticket === generation) { showError(err.message); start.disabled = false; }
        }
    }
    async function loadHistory(preferred) {
        const runs = await request(endpoint);
        history.replaceChildren();
        for (const run of runs) {
            const option = text("option", `${run.createdAt} · ${states[run.status] || run.status}`);
            option.value = run.id;
            history.append(option);
        }
        if (!runs.length) { status.textContent = "尚未分析，点击“开始分析”生成报告。"; history.disabled = true; return; }
        history.disabled = false;
        history.value = runs.some(r => r.id === preferred) ? preferred : runs[0].id;
        await loadRun(history.value);
    }
    history.addEventListener("change", () => loadRun(history.value));
    start.addEventListener("click", async () => {
        start.disabled = true;
        error.hidden = true;
        try {
            const run = await request(endpoint, {method: "POST"});
            await loadHistory(run.id);
        } catch (err) { showError(err.message); start.disabled = false; }
    });
    window.addEventListener("pagehide", () => { clearTimeout(timer); stopStream(); generation++; });
    loadHistory().catch(err => showError(err.message));
})();
