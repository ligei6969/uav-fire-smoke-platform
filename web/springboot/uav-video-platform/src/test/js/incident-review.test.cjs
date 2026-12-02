const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
    constructor() { this.children = []; this.events = {}; this.value = ''; this.checked = false; }
    append(node) { this.children.push(node); }
    replaceChildren() { this.children = []; }
    addEventListener(name, callback) { this.events[name] = callback; }
    focus() { this.focused = true; }
}
const script = fs.readFileSync(path.join(__dirname, '../../main/resources/static/js/incident-review.js'), 'utf8');
const settle = () => new Promise(resolve => setImmediate(resolve));
function state(id = null) {
    return {status: id ? 'UNCERTAIN' : 'PENDING_REVIEW', latestReviewId: id,
        history: id ? [{id, previousReviewId: '2', status: 'UNCERTAIN', reviewer: '人工测试者', note: '前次依据'}] : []};
}
async function boot(responses) {
    const names = ['incident-detail', 'human-review-form', 'human-review-fields', 'human-review-status',
        'human-review-error', 'human-review-decision', 'human-review-reload', 'human-review-base',
        'human-review-history', 'human-review-reason-group', 'human-review-confirm',
        'human-review-name', 'human-review-note', 'human-review-reason'];
    const nodes = Object.fromEntries(names.map(id => [id, new Element()]));
    nodes['incident-detail'].dataset = {caseId: '1', snapshotHash: 'a'.repeat(64)};
    nodes['human-review-form'].reportValidity = () => nodes['human-review-confirm'].checked;
    nodes['human-review-form'].reset = () => {
        for (const id of ['human-review-decision', 'human-review-note', 'human-review-name']) nodes[id].value = '';
        nodes['human-review-confirm'].checked = false;
    };
    const requests = [];
    vm.runInNewContext(script, {
        document: {getElementById: id => nodes[id], createElement: () => new Element()},
        fetch: async (url, options) => {
            requests.push(options);
            const response = responses.shift();
            assert.ok(response, 'unexpected request');
            return {ok: !response.error, json: async () => response.error
                ? {success: false, message: response.error} : {success: true, data: response}};
        }
    });
    await settle();
    const submit = () => nodes['human-review-form'].events.submit({preventDefault() {}});
    return {nodes, requests, submit};
}
test('initial state does not pre-confirm and distinguishes previous human version', async () => {
    const {nodes, requests} = await boot([state('3')]);
    assert.match(nodes['human-review-base'].textContent, /版本 3/);
    assert.match(nodes['human-review-base'].textContent, /前次依据/);
    assert.equal(nodes['human-review-confirm'].checked, false);
    assert.equal(nodes['human-review-decision'].value, '');
    assert.match(nodes['human-review-history'].children[0].textContent, /前一版本 2/);
    assert.equal(requests.length, 1);
});
test('conflict preserves draft, focuses error, and requires reload plus human reconfirmation', async () => {
    const {nodes, requests, submit} = await boot([state('3'), {error: '复核状态已变化'}, state('4'), state('5')]);
    nodes['human-review-decision'].value = 'FALSE_POSITIVE';
    nodes['human-review-name'].value = '人工测试者';
    nodes['human-review-note'].value = '本人查看证据后的依据';
    nodes['human-review-reason'].value = 'cloud';
    nodes['human-review-confirm'].checked = true;
    await submit();
    const body = JSON.parse(requests[1].body);
    assert.equal(body.expectedReviewId, '3');
    assert.equal(body.snapshotHash, 'a'.repeat(64));
    assert.equal(body.falsePositiveReason, 'cloud');
    assert.equal(nodes['human-review-fields'].disabled, true);
    assert.equal(nodes['human-review-error'].focused, true);
    assert.equal(nodes['human-review-note'].value, '本人查看证据后的依据');
    await nodes['human-review-reload'].events.click();
    assert.equal(nodes['human-review-fields'].disabled, false);
    assert.equal(nodes['human-review-confirm'].checked, false);
    assert.match(nodes['human-review-base'].textContent, /版本 4/);
    await submit();
    assert.equal(requests.length, 3, 'must not re-submit without confirmation');
    nodes['human-review-confirm'].checked = true;
    await submit();
    assert.equal(JSON.parse(requests[3].body).expectedReviewId, '4');
    assert.match(nodes['human-review-status'].textContent, /已保存，原始分析未修改/);
    assert.equal(nodes['human-review-note'].value, '');
});
test('read failure disables writes and first review is explicit', async () => {
    const {nodes} = await boot([{error: '服务不可用'}]);
    assert.equal(nodes['human-review-fields'].disabled, true);
    assert.equal(nodes['human-review-error'].hidden, false);
    const fresh = await boot([state()]);
    assert.match(fresh.nodes['human-review-base'].textContent, /首次复核记录/);
});
