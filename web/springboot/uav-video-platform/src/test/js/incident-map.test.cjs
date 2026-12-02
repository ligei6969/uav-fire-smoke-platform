const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('unavailable map collapses empty canvas while preserving page content', async () => {
    const nodes = {'incident-detail': {dataset: {caseId: '1'}}, 'incident-map': {hidden: false},
        'incident-map-warning': {hidden: true}};
    const script = fs.readFileSync(path.join(__dirname, '../../main/resources/static/js/incident-detail.js'), 'utf8');
    vm.runInNewContext(script, {document: {getElementById: id => nodes[id]},
        fetch: async () => ({ok: false, json: async () => ({message: '地图不可用'})})});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(nodes['incident-map'].hidden, true);
    assert.equal(nodes['incident-map-warning'].hidden, false);
    assert.match(nodes['incident-map-warning'].textContent, /地图不可用/);
});
