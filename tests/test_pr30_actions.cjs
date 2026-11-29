const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const js = fs.readFileSync('app/web/app.js', 'utf8');
const css = fs.readFileSync('app/web/style.css', 'utf8');

test('request actions use named SVG controls with native tooltip', () => {
  const start = js.indexOf('const actionIconPaths=');
  const end = js.indexOf('function empty(', start);
  assert.ok(start >= 0 && end > start, 'Action widget must be present');
  const source = js.slice(start, end);
  class Element {
    constructor() { this.attrs = {}; this.children = []; this.listeners = {}; this.dataset = {}; }
    setAttribute(k,v) { this.attrs[k] = v; }
    append(x) { this.children.push(x); }
    addEventListener(k,v) { this.listeners[k] = v; }
  }
  const doc = {createElement:()=>new Element(), createElementNS:()=>new Element()};
  const make = vm.runInNewContext(source + '\nactionButton', {document:doc});
  for (const name of ['Szczegóły','Pobierz wniosek PDF','Pokaż PDF','Usuń PDF','Dodaj PDF','Zatwierdź','Odrzuć']) {
    let count = 0;
    const element = make(name, () => { count++; });
    assert.equal(element.attrs.title, name);
    assert.equal(element.attrs['aria-label'], name);
    assert.equal(element.children.length, 1);
    assert.ok(element.children[0].children.length > 0, 'SVG must have paths');
    element.listeners.click();
    assert.equal(count, 1);
  }
  assert.match(css, /\.action-icon:focus-visible/);
  assert.match(css, /\.table-actions\{/);
});
