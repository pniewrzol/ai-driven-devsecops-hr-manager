// Native Node tests execute the actual browser validation functions in a tiny fake DOM.
// No external test dependencies; comprehensive browser/E2E tests remain manual.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.resolve(__dirname, '../app/web/app.js'), 'utf8');
function extract(from, until) {
  const begin = source.indexOf(from), end = source.indexOf(until, begin);
  assert.ok(begin >= 0 && end > begin, 'Expected real JS function in app/web/app.js');
  return source.slice(begin, end);
}
const fieldValidatorCode = extract('function polishFieldValidation(field){', '\ndocument.querySelectorAll');
const dateValidatorCode = extract('function validateDates(){', '\n[dateFrom,dateTo].forEach');

function mockField(initial = '') {
  const handlers = new Map(), classes = new Set(), attrs = new Map();
  const field = {
    value: initial, type: 'date', minLength: 0, maxLength: 100,
    validity: {valueMissing:false,typeMismatch:false,tooShort:false,tooLong:false,
      patternMismatch:false,rangeUnderflow:false,rangeOverflow:false,
      stepMismatch:false,badInput:false,customError:false},
    classList: {
      add:v=>classes.add(v), remove:v=>classes.delete(v),
      contains:v=>classes.has(v), toggle:(v,yes)=>yes?classes.add(v):classes.delete(v)
    },
    setCustomValidity(text) { this.validationMessage=text; this.validity.customError=Boolean(text); },
    setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k),
    getAttribute:k=>attrs.get(k),
    addEventListener:(name,fn)=>handlers.set(name,fn),
    fire:name=>handlers.get(name)?.()
  };
  return field;
}

test('initially empty dates are neutral; invalid range gains red error and clears',()=>{
  const start=mockField(), end=mockField();
  const feedback={ hidden:true, textContent:'' };
  const context={dateFrom:start,dateTo:end,$:id=>{
    assert.equal(id,'leaveDateError');return feedback;
  }};
  const validateDates=vm.runInNewContext(dateValidatorCode+'\nvalidateDates;',context);
  assert.equal(validateDates(),true);
  assert.equal(feedback.hidden,true);
  assert.equal(end.classList.contains('field-invalid'),false);
  start.value='2026-11-19';end.value='2026-11-15';
  assert.equal(validateDates(),false);
  assert.equal(end.classList.contains('field-invalid'),true);
  assert.equal(end.getAttribute('aria-invalid'),'true');
  assert.equal(feedback.hidden,false);
  assert.match(feedback.textContent,/Data zakończenia nie może być wcześniejsza/);
  end.value='2026-11-19';
  assert.equal(validateDates(),true); // same-day leave is valid
  assert.equal(end.classList.contains('field-invalid'),false);
  assert.equal(end.getAttribute('aria-invalid'),undefined);
  assert.equal(feedback.hidden,true);
});

test('native required error is shown only after invalid event, and clears on input',()=>{
  const field=mockField();
  field.validity.valueMissing=true;
  const validate=vm.runInNewContext(fieldValidatorCode+'\npolishFieldValidation;');
  validate(field);
  assert.equal(field.classList.contains('field-invalid'),false);
  field.fire('invalid');
  assert.equal(field.classList.contains('field-invalid'),true);
  assert.equal(field.validationMessage,'To pole jest wymagane.');
  field.value='2026-11-19';field.validity.valueMissing=false;field.fire('input');
  assert.equal(field.classList.contains('field-invalid'),false);
  assert.equal(field.validationMessage,'');
});

test('native invalid handler preserves custom date-order validation',()=>{
  const field=mockField('2026-11-15');
  const validate=vm.runInNewContext(fieldValidatorCode+'\npolishFieldValidation;');
  validate(field);
  field.setCustomValidity('Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.');
  field.fire('invalid');
  assert.equal(field.validationMessage,'Data zakończenia nie może być wcześniejsza niż data rozpoczęcia.');
  assert.equal(field.classList.contains('field-invalid'),true);
});

// Regression: search filters and the actual new-request form have separate selects.
test('new leave request form offers remote work, not only the search filter', () => {
  const html = fs.readFileSync(path.resolve(__dirname, '../app/web/index.html'), 'utf8');
  const form = html.match(/<form id="leaveForm">([\s\S]*?)<\/form>/);
  assert.ok(form, 'New request form must be present');
  const select = form[1].match(/<select name="leave_type" required>([\s\S]*?)<\/select>/);
  assert.ok(select, 'New request type selector must be present');
  const values = [...select[1].matchAll(/<option value="([^"]+)">([^<]+)<\/option>/g)];
  assert.ok(values.some(([, kind, label]) => kind === 'REMOTE_WORK' && label === 'Praca zdalna'));
  assert.equal(values.filter(([, kind]) => kind === 'REMOTE_WORK').length, 1);
});
