// Dependency-free DOM contract tests, not browser or visual acceptance.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
    constructor(tag = 'div') { this.tagName = tag; this.children = []; this.events = {}; this.value = ''; }
    set textContent(value) { this.content = String(value); this.children = []; }
    get textContent() { return (this.content || '') + this.children.map(node => node.textContent).join(' '); }
    set innerHTML(value) { throw new Error('Untrusted content must not be rendered as HTML'); }
    get options() { return this.children; }
    append(...nodes) { this.children.push(...nodes); }
    replaceChildren(...nodes) { this.content = ''; this.children = nodes; }
    addEventListener(name, callback) { this.events[name] = callback; }
}
const script = fs.readFileSync(path.join(__dirname, '../../main/resources/static/js/fire-agent.js'), 'utf8');
async function render(trace) {
    const nodes = new Map();
    for (const name of ['incident-detail', 'fire-agent-panel', 'fire-agent-start', 'fire-agent-status',
        'fire-agent-history', 'fire-agent-error', 'fire-agent-result']) nodes.set(name, new Element());
    nodes.get('incident-detail').dataset = {caseId: '1'};
    const run = {id: '8', caseId: '1', status: 'COMPLETED', createdAt: 'test-date', trace};
    vm.runInNewContext(script, {
        document: {getElementById: id => nodes.get(id), createElement: tag => new Element(tag)},
        window: {addEventListener() {}}, setTimeout, clearTimeout,
        fetch: async url => ({ok: true, json: async () => ({success: true,
            data: url.endsWith('/agent-runs') ? [run] : run})})
    });
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(nodes.get('fire-agent-error').hidden, true);
    return nodes.get('fire-agent-result');
}
function trace() {
    return {model_provider: 'anthropic', model_name: 'test', validation_result: {status: 'ACCEPTED'},
        model_interpretation: {interpretation_summary: '<script>not HTML</script>',
            evidence_explanations: [{evidence_id: '10', explanation: '需要人工回看。'}]},
        input_json: {summary: {}, evidence: [
            {id: '10', videoTimeSec: 1.5, videoEvidenceUrl: '/videos/9?attempt=2&timeSec=1.5'},
            {id: '11', videoTimeSec: 2, videoEvidenceUrl: 'javascript:alert(1)'}]},
        output_json: {simulation: true, priority: 'HUMAN_REVIEW', incident_summary: '后端固定摘要',
            suspected_fire_assessment: '后端固定评估', evidence_ids: ['10', '11'],
            evidence_reasoning: ['后端依据'], recommended_actions: [], uncertainties: [], missing_data: [], safety_notes: []}};
}
function flatten(node) { return [node, ...node.children.flatMap(flatten)]; }

test('accepted interpretation is separate text and links only reference frozen local video', async () => {
    const result = await render(trace());
    assert.match(result.textContent, /模型解释（不是现场事实）/);
    assert.match(result.textContent, /<script>not HTML<\/script>/);
    assert.match(result.textContent, /后端固定摘要/);
    const links = flatten(result).filter(node => node.tagName === 'a');
    assert.equal(links.length, 1);
    assert.equal(links[0].href, '/videos/9?attempt=2&timeSec=1.5');
});

test('rejected raw model text is audit-only while adopted report stays visible', async () => {
    const value = trace();
    value.degraded = true;
    value.error_message = 'LLM_REPORT_INVALID';
    value.validation_result.status = 'REJECTED';
    const result = await render(value);
    assert.match(result.textContent, /已回退规则/);
    assert.match(result.textContent, /仅供审计，不作为操作依据/);
    assert.doesNotMatch(result.children.filter(node => node.tagName === 'p').map(node => node.textContent).join(' '), /not HTML/);
    assert.match(flatten(result).find(node => node.tagName === 'pre').textContent, /not HTML/);
});

test('cache offers original run instead of presenting a new model response', async () => {
    const value = trace();
    value.cache_hit = true;
    value.cache_source_run_id = '5';
    value.validation_result.status = 'REUSED';
    value.model_interpretation = null;
    const result = await render(value);
    assert.match(result.textContent, /本次未调用模型/);
    const button = flatten(result).find(node => node.tagName === 'button');
    assert.ok(button.events.click);
    assert.match(button.textContent, /来源运行/);
    assert.doesNotMatch(result.textContent, /模型解释（不是现场事实）/);
});

test('no evidence does not claim model participation; legacy runs remain readable', async () => {
    const value = trace();
    value.validation_result.status = 'NOT_CALLED';
    value.model_interpretation = null;
    assert.match((await render(value)).textContent, /规则报告 · 后端事实整理，未调用大模型/);
    delete value.validation_result;
    const legacy = await render(value);
    assert.match(legacy.textContent, /旧版分析记录/);
    assert.match(legacy.textContent, /后端固定摘要/);
});

test('new backend facts remain expandable rather than overwhelming review flow', async () => {
    const value = trace();
    value.input_json.summary.fact_snapshot = {detection_statistics: {}, waypoints: [],
        candidate_count: 0, event_candidates: []};
    const result = await render(value);
    assert.doesNotMatch(result.children.filter(node => node.tagName === 'p').map(node => node.textContent).join(' '), /后端固定摘要/);
    const detail = result.children.find(node => node.tagName === 'details');
    assert.match(detail.textContent, /后端固定摘要/);
    assert.match(detail.textContent, /后端检测事实/);
    assert.equal(detail.open, undefined);
});
