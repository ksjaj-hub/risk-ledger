'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const { prepare, preview } = require('./alerts');

const doc = 'https://www.sec.gov/Archives/example';
const first = { date: '2026-12-01', status: 'open' };
const next = { date: '2026-12-02', status: 'worsened', sources: [doc] };
const criterion = { side: 'resolved', measure: 'Filing received', state: 'not_met' };

function sample(rows, overrides = {}) {
  return prepare({ filing: ['ABC', 'XYZ'] }, id => ({
    id, title: 'Filing deadline', history: [first, ...rows],
    status: rows.at(-1)?.status || first.status,
    numeric_criteria: { items: [criterion] }, ...overrides,
  }));
}

test('first records, wording changes and unchanged criteria stay quiet', () => {
  const feed = sample([{ ...first, note: 'Updated', criteria_change: {
    item: 0, from: 'not_met', to: 'not_met',
  } }]);
  assert.deepEqual(preview(feed, 'ABC', '2026-11-30').messages, []);
});

test('deduplicate watchlists and retain two transitions on the same date', () => {
  const feed = sample([next, { ...next, status: 'resolved' }]);
  const result = preview(feed, 'abc, ABC xyz NONE', first.date);
  assert.deepEqual(result.unknown, ['NONE']);
  assert.equal(result.messages.length, 1);
  const [message] = result.messages;
  assert.equal(message.subject, 'ABC, XYZ — Filing deadline');
  assert.equal(message.status, 'open → worsened → resolved');
  assert.deepEqual(message.sources, [doc]);
  assert.deepEqual(message.remaining, []);
  assert.equal(preview(feed, 'ABC', next.date).messages.length, 0);
  assert.equal(preview(feed, 'NONE', first.date).messages.length, 0);
});

test('criterion changes count without a status transition', () => {
  const feed = sample([{ ...next, status: 'open', criteria_change: {
    item: 0, from: 'not_met', to: 'met', doc,
  } }], { numeric_criteria: { items: [{ ...criterion, state: 'met' }, criterion] } });
  const [message] = preview(feed, 'abc', first.date).messages;
  assert.equal(message.changes[0].condition.to, 'met');
  assert.deepEqual(message.remaining, [{ item: 1, measure: criterion.measure }]);
  assert.equal(message.needsReview, false);
});

test('raw observations, restricted labels and unapproved links stay out', () => {
  const feed = sample([{ ...next, note: 'Unfiltered note', sources: [
    'https://www.sec.gov.example.org/doc', 'https://www.sec.gov/%56IX',
  ] }], {
    title: 'VIX 987', numeric_criteria: { items: [
      { ...criterion, measure: 'NFCI 456', latest: 'Raw reading' },
      { ...criterion, series: 'VIXCLS', measure: 'Value 123' },
    ] },
  });
  const [message] = preview(feed, 'ABC', first.date).messages;
  assert.equal(message.needsReview, true);
  assert.deepEqual(message.sources, []);
  assert.doesNotMatch(JSON.stringify(feed), /vix|nfci|987|456|123|raw reading|unfiltered/i);
});

test('invalid history, unknown criteria and invalid dates stop the preview', () => {
  assert.throws(() => sample([next], { status: 'open' }));
  assert.throws(() => sample([next, first]));
  assert.throws(() => sample([{ ...next, criteria_change: {
    item: 4, from: 'not_met', to: 'met',
  } }]));
  assert.throws(() => preview(sample([]), 'ABC', '2026-02-30'));
});
