const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('app/web/leave-ui.js', 'utf8');
const start = source.indexOf('// Polish plural form');
const stop = source.indexOf('export function createLeaveUI', start);
assert(start >= 0 && stop > start, 'The calendar helpers must remain defined');
const helpers = vm.runInNewContext(source.slice(start, stop) + '\n({requestCountLabel,calendarEventClass,calendarAccessibleLabel})');
const {requestCountLabel, calendarEventClass, calendarAccessibleLabel} = helpers;

test('Polish singular/paucal/plural counts including teens and hundreds', () => {
  const cases = [
    [0, '0 wniosków'], [1, '1 wniosek'], [2, '2 wnioski'],
    [4, '4 wnioski'], [5, '5 wniosków'], [11, '11 wniosków'],
    [12, '12 wniosków'], [14, '14 wniosków'], [21, '21 wniosków'],
    [22, '22 wnioski'], [24, '24 wnioski'], [25, '25 wniosków'],
    [101, '101 wniosków'], [102, '102 wnioski'], [112, '112 wniosków']
  ];
  for (const [count, expected] of cases) assert.equal(requestCountLabel(count), expected);
});

test('Calendar colors distinguish approved vacation, sick leave, other and pending', () => {
  const event = (leave_type, status) => ({leave_type, status});
  assert.equal(calendarEventClass([event('VACATION', 'APPROVED')]), 'has-approved-vacation');
  assert.equal(calendarEventClass([event('SICK', 'APPROVED')]), 'has-approved-sick');
  assert.equal(calendarEventClass([event('OTHER', 'APPROVED')]), 'has-approved-other');
  assert.equal(calendarEventClass([event('REMOTE_WORK', 'APPROVED')]), 'has-approved-remote');
  assert.equal(calendarEventClass([event('VACATION', 'PENDING')]), 'has-pending');
  assert.equal(calendarEventClass([event('VACATION', 'REJECTED')]), '');
  assert.equal(calendarEventClass([]), '');
});

test('Calendar mixed tile is shown when multiple active event types or statuses coexist', () => {
  const event = (leave_type, status) => ({leave_type, status});
  assert.equal(calendarEventClass([event('SICK','APPROVED'),event('VACATION','APPROVED')]), 'has-mixed');
  assert.equal(calendarEventClass([event('VACATION','PENDING'),event('SICK','PENDING')]), 'has-mixed');
  assert.equal(calendarEventClass([event('VACATION','PENDING'),event('OTHER','PENDING')]), 'has-mixed');
  assert.equal(calendarEventClass([event('VACATION','PENDING'),event('VACATION','PENDING')]), 'has-pending');
  assert.equal(calendarEventClass([event('SICK','APPROVED'),event('SICK','APPROVED')]), 'has-approved-sick');
  assert.equal(calendarEventClass([event('SICK','APPROVED'),event('SICK','PENDING')]), 'has-mixed');
  assert.equal(calendarEventClass([event('VACATION','APPROVED'),event('VACATION','APPROVED')]), 'has-approved-vacation');
  assert.equal(calendarEventClass([event('SICK','REJECTED'),event('VACATION','PENDING')]), 'has-pending');
});

test('Day-off mark and colored tiles are supported in light and dark themes', () => {
  const css = fs.readFileSync('app/web/style.css', 'utf8');
  for (const cls of ['has-approved-vacation','has-approved-sick','has-approved-other','has-approved-remote','has-pending','has-mixed']) {
    assert.match(css, new RegExp('\\.calendar-day\\.' + cls + '\\{background:'));
    assert.match(css, new RegExp(':root\\[data-theme="dark"\\] \\.calendar-day\\.' + cls + '\\{background:'));
  }
  // A holiday with an overlapping request keeps its own full-tile color.
  assert.ok(css.includes('.calendar-day.is-dayoff:is(.has-approved-vacation,.has-approved-sick,.has-approved-other,.has-pending,.has-mixed){background:#ffdedf'));
  assert.ok(css.includes('.calendar-day.is-dayoff:is(.has-approved-vacation,.has-approved-sick,.has-approved-other,.has-pending,.has-mixed){background:#55232d'));
  assert.match(source, /requestCountLabel\(events\.length\)/);
  assert.match(source, /button\.classList\.add\('is-dayoff'\)/);
});

test('Holiday names are shortened only in tiles, not in detailed view', () => {
  const start = source.indexOf('function holidayTileLabel');
  const stop = source.indexOf('export function createLeaveUI', start);
  assert(start >= 0 && stop > start);
  const label = vm.runInNewContext(source.slice(start, stop) + '\nholidayTileLabel');
  assert.equal(label('Wigilia Bożego Narodzenia'), 'Wigilia');
  assert.equal(label('Drugi dzień Bożego Narodzenia'), 'Drugi dzień świąt');
  assert.equal(label('Boże Narodzenie'), 'Boże Narodzenie');
  assert.ok(source.includes("day.name+' ('"));
});

test('Calendar accessible names start with the visible label and preserve context', () => {
  assert.equal(calendarAccessibleLabel(1,'2026-12-01',null,0,[]),
    '1, 2026-12-01, 0 wniosków');
  assert.equal(calendarAccessibleLabel(24,'2026-12-24','Wigilia Bożego Narodzenia',2,['Urlop','Praca zdalna']),
    '24 Wigilia 2 wnioski, 2026-12-24, Wolne, Wigilia Bożego Narodzenia, Urlop; Praca zdalna');
  assert.equal(calendarAccessibleLabel(26,'2026-12-26','Drugi dzień Bożego Narodzenia',0,[]),
    '26 Drugi dzień świąt, 2026-12-26, Wolne, Drugi dzień Bożego Narodzenia, 0 wniosków');
  assert.match(source, /button\.dataset\.date=dateString/);
  assert.match(source, /button\.setAttribute\('aria-label',calendarAccessibleLabel\(/);
});
