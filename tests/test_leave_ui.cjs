const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness() {
  const elements = new Map(), pending = [], rendered = [], errors = [], timers = [];
  class Element {
    constructor() {
      this.children = []; this.listeners = {}; this.fields = {};
      this.elements = { year: {value: ''} };
    }
    addEventListener(type, fn) { this.listeners[type] = fn; }
    replaceChildren(...children) { this.children = children; }
    append(...children) { this.children.push(...children); }
  }
  const document = {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, new Element());
      return elements.get(id);
    },
    createElement() { return new Element(); },
  };
  const FormData = class {
    constructor(form) { this.form = form; }
    [Symbol.iterator]() { return Object.entries(this.form.fields)[Symbol.iterator](); }
  };
  const source = fs.readFileSync('app/web/leave-ui.js', 'utf8');
  const create = vm.runInNewContext(source.replace('export function', 'function') + '\ncreateLeaveUI', {
    document, FormData, URLSearchParams, window: {setTimeout(fn) { timers.push(fn); }},
  });
  const ui = create({
    api(path) {
      return new Promise((resolve, reject) => pending.push({path, resolve, reject}));
    },
    notice(message) { errors.push(message); },
    render(_target, rows) { rendered.push(rows); },
  });
  const form = elements.get('leaveSearchForm');
  const caption = () => elements.get('leavePagination').children[1].textContent;
  return {ui, form, pending, rendered, errors, timers, caption};
}

const page = (total, id) => ({total, items: [{id}], page: 1, pages: Math.ceil(total / 20)});

test('older unfiltered response cannot replace newer filtered results or pager', async () => {
  const h = harness();
  const old = h.ui.loadLeavePage();
  h.form.fields.name = 'test@example.test';
  const filtered = h.form.listeners.submit({preventDefault() {}});
  assert.equal(new URL(h.pending[1].path, 'https://hr.example.test').searchParams.get('name'), 'test@example.test');
  h.pending[1].resolve(page(1, 2));
  await filtered;
  h.pending[0].resolve(page(166, 1));
  await old;
  assert.equal(h.caption(), 'Strona 1 z 1 · 1 wyników');
  assert.deepEqual(h.rendered, [[{id: 2}]]);
});

test('stale failed search cannot show an error over a successful newer search', async () => {
  const h = harness();
  const old = h.form.listeners.submit({preventDefault() {}});
  const fresh = h.form.listeners.submit({preventDefault() {}});
  h.pending[1].resolve(page(1, 2));
  await fresh;
  h.pending[0].reject(new Error('old search failed'));
  await old;
  assert.deepEqual(h.errors, []);
  assert.equal(h.caption(), 'Strona 1 z 1 · 1 wyników');
});

test('reset invalidates in-flight results even before scheduled unfiltered query starts', async () => {
  const h = harness();
  h.form.fields.name = 'test';
  const old = h.ui.loadLeavePage();
  h.form.listeners.reset();
  h.form.fields = {}; // Native reset precedes the scheduled request.
  h.pending[0].resolve(page(1, 2));
  await old;
  assert.deepEqual(h.rendered, []);
  const fresh = h.timers[0]();
  h.pending[1].resolve(page(166, 1));
  await fresh;
  assert.equal(h.caption(), 'Strona 1 z 9 · 166 wyników');
  assert.deepEqual(h.rendered, [[{id: 1}]]);
});

test('current request failures remain visible to the user', async () => {
  const h = harness();
  const fresh = h.form.listeners.submit({preventDefault() {}});
  h.pending[0].reject(new Error('current search failed'));
  await fresh;
  assert.deepEqual(h.errors, ['current search failed']);
});
