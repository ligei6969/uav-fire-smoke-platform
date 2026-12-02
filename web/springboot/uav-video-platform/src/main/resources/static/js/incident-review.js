(() => {
    "use strict";
    const root = document.getElementById("incident-detail");
    const form = document.getElementById("human-review-form");
    if (!root || !form) return;
    const fields = document.getElementById("human-review-fields");
    const status = document.getElementById("human-review-status");
    const error = document.getElementById("human-review-error");
    const decision = document.getElementById("human-review-decision");
    const reload = document.getElementById("human-review-reload");
    const base = document.getElementById("human-review-base");
    const labels = {PENDING_REVIEW: "待人工复核", CONFIRMED: "人工确认", FALSE_POSITIVE: "误报", UNCERTAIN: "仍不确定"};
    const endpoint = `/api/fire-incidents/${root.dataset.caseId}/reviews`;
    let latestReviewId = null;
    let busy = false;
    async function request(options) {
        const response = await fetch(endpoint, options);
        const payload = await response.json().catch(() => null);
        if (!response.ok || !payload?.success) throw new Error(payload?.message || "读取/保存失败，请重新读取复核记录后再提交。");
        return payload.data;
    }
    function render(state) {
        latestReviewId = state.latestReviewId;
        status.textContent = `当前人工结论：${labels[state.status] || state.status}`;
        const previous = state.history[0];
        if (base) base.textContent = previous
            ? `本次将基于版本 ${latestReviewId} 追加记录。前一结论：${labels[previous.status] || previous.status}；${previous.reviewer}：${previous.note}`
            : "尚无人工结论；本次保存将建立首次复核记录，不修改冻结证据。";
        const list = document.getElementById("human-review-history");
        list.replaceChildren();
        for (const row of state.history) {
            const item = document.createElement("li");
            item.textContent = `${row.createdAt} · ${labels[row.status] || row.status} · ${row.reviewer}：${row.note}`
                + `；版本 ${row.id}，前一版本 ${row.previousReviewId || "无（首次）"}`
                + (row.falsePositiveReason ? `；误报原因：${row.falsePositiveReason}` : "")
                + (row.simulation ? "；SIMULATION / UNVERIFIED" : "");
            list.append(item);
        }
        if (!state.history.length) {
            const item = document.createElement("li"); item.textContent = "尚无人工结论，AI 分析不会自动完成复核。"; list.append(item);
        }
    }
    async function load() {
        if (busy) return;
        busy = true; fields.disabled = true; reload.disabled = true; error.hidden = true;
        try {
            render(await request()); fields.disabled = false;
            document.getElementById("human-review-confirm").checked = false;
        }
        catch (err) { error.textContent = err.message; error.hidden = false; status.textContent = "复核状态读取失败，不允许提交。"; }
        finally { busy = false; reload.disabled = false; }
    }
    decision.addEventListener("change", () => {
        document.getElementById("human-review-reason-group").hidden = decision.value !== "FALSE_POSITIVE";
        document.getElementById("human-review-confirm").checked = false;
    });
    form.addEventListener("submit", async event => {
        event.preventDefault();
        if (busy || !form.reportValidity()) return;
        const body = {snapshotHash: root.dataset.snapshotHash, expectedReviewId: latestReviewId, status: decision.value,
            reviewer: document.getElementById("human-review-name").value.trim(), note: document.getElementById("human-review-note").value.trim(),
            falsePositiveReason: decision.value === "FALSE_POSITIVE" ? document.getElementById("human-review-reason").value : null,
            humanConfirmed: document.getElementById("human-review-confirm").checked};
        busy = true; fields.disabled = true; reload.disabled = true; error.hidden = true; status.textContent = "正在保存人工复核…";
        try {
            render(await request({method: "POST", headers: {"Content-Type": "application/json", "X-Review-Intent": "human-review"}, body: JSON.stringify(body)}));
            form.reset(); document.getElementById("human-review-reason-group").hidden = true;
            status.textContent += " · 已保存，原始分析未修改。"; fields.disabled = false;
        } catch (err) {
            error.textContent = `${err.message} 请先重新读取记录，核对最新结论后再提交。`;
            error.hidden = false; error.focus(); status.textContent = "本次保存未确认成功，请重新读取记录。";
        } finally { busy = false; reload.disabled = false; }
    });
    reload.addEventListener("click", load);
    load();
})();
