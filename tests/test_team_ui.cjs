const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function harness(result) {
  const elements = new Map(), calls = [];
  class Element {
    constructor(tag) { this.tag = tag; this.children = []; this.events = {}; this.value = ''; this.textContent = ''; this.className = ''; }
    append(...children) { this.children.push(...children); }
    replaceChildren(...children) { this.children = children; }
    addEventListener(type, cb) { this.events[type] = cb; }
  }
  const document = {
    getElementById(id) { if (!elements.has(id)) elements.set(id, new Element(id)); return elements.get(id); },
    createElement(tag) { return new Element(tag); },
  };
  const notices = [];
  const source = fs.readFileSync('app/web/team-ui.js', 'utf8').replace('export function createTeamUI', 'function createTeamUI');
  const create = vm.runInNewContext(source + '\ncreateTeamUI', {document, Date, URLSearchParams});
  const ui = create({
    api: async url => { calls.push(url); return result; },
    notice: (...args) => notices.push(args),
  });
  return {ui, calls, elements, notices, document};
}

test('Manager team widget loads a chosen date, summary and sanitized rows', async () => {
  const data = {
    date: '2027-06-07', total: 2,
    note: 'To plan, not actual attendance',
    summary: {REMOTE_PLANNED: 1, ABSENT_VACATION: 1},
    employees: [
      {employee_id: 2, name: '<img src=x onerror=alert(1)>', status: 'REMOTE_PLANNED', status_label: 'Praca zdalna'},
      {employee_id: 3, name: 'Jan Kowalski', status: 'ABSENT_VACATION', status_label: 'Urlop'},
    ],
  };
  const h = harness(data);
  h.document.getElementById('teamDay').value = '2027-06-07';
  await h.ui.load();
  assert.equal(h.calls[0], '/team/availability?day=2027-06-07');
  const children = h.elements.get('teamAvailability').children;
  assert.equal(children[0].className, 'team-summary');
  assert.equal(children[2].tag, 'table');
  assert.equal(children[2].children[1].children.length, 2);
  assert.equal(children[2].children[1].children[0].children[0].textContent, data.employees[0].name);
  assert.equal(children[2].children[1].children[0].children[1].children[0].textContent, 'Praca zdalna');
  h.ui.reset();
  assert.equal(h.elements.get('teamAvailability').children.length, 0);
});

test('Team widget refreshes when selected date changes', async () => {
  const h = harness({summary: {}, employees: [], note: 'Plan'});
  const date = h.document.getElementById('teamDay');
  date.value = '2027-12-25';
  await date.events.change();
  assert.equal(h.calls[0], '/team/availability?day=2027-12-25');
  assert.match(h.elements.get('teamAvailability').children[2].textContent, /Brak aktywnych/);
});
