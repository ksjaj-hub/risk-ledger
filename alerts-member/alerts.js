'use strict';

// Accept only direct official links. Missing evidence flags a preview for review.
const agencies = new Set([
  'sec.gov', 'federalreserve.gov', 'bls.gov', 'whitehouse.gov', 'govinfo.gov',
  'rbi.org.in', 'ecb.europa.eu', 'financialresearch.gov', 'federalregister.gov',
  'treasury.gov', 'commerce.gov', 'bis.gov', 'congress.gov',
]);

function restricted(value) {
  return /vix|nfci|national financial conditions index|chicago fed financial conditions index|cboe volatility index/i.test(value);
}

function official(link) {
  const match = /^https:\/\/(?:www\.)?([a-z0-9.-]+)\/[^\s\\]*$/i.exec(link);
  if (!match || !agencies.has(match[1].toLowerCase())) return false;
  try {
    return !restricted(decodeURIComponent(link));
  } catch {
    return false;
  }
}

// Match exact wording so an edited rule never inherits an outdated summary.
const shortCopy = new Map([
  ["US government funding expires on 11 December 2026",
    "US government funding"],
  ["Fed raises rates as inflation re-accelerates",
    "Fed rate policy"],
  ["India: Reserve Bank raises its repo rate to 5.50%, then by 0.50 points to 6.00%",
    "India’s policy rate"],
  ["Nvidia: CEO turmoil, a late quarterly filing and government inquiries including the SEC",
    "Nvidia filings and SEC inquiry"],
  ["1 signed law that funds the government for at least 30 days beyond 2026-12-11",
    "A signed law funds the government for at least 30 days past Dec 11."],
  ["Funding lapses: no law in force at 00:00 on 2026-12-12",
    "No funding law was in force at midnight on Dec 12."],
  ["An SEC inquiry confirmed by the company or the SEC is closed without action, or settled with terms disclosed",
    "The SEC inquiry closes without action or settles with terms disclosed."],
  ["The next annual or quarterly report is filed by its SEC deadline, with 0 late-filing notices (Form 12b-25) and 0 notices that earlier statements cannot be relied on (Form 8-K, Item 4.02)",
    "The next report is on time, with no late filing or notice of unreliable statements."],
  ["1 late-filing notice (Form 12b-25) or 1 non-reliance notice (Form 8-K, Item 4.02)",
    "A late filing or a notice of unreliable statements."],
  ["One FOMC statement without a reference to possible further increases, or a median projection showing no higher rate at the end of the following year than the current range",
    "The Fed omits further hikes from its statement or projects no higher rate by the end of next year."],
  ["12-month CPI inflation lower than the month before, in the 2 most recent months that have a published figure",
    "Year-over-year inflation falls in both of the latest two monthly CPI reports."],
  ["2 scheduled Monetary Policy Committee meetings in a row with no increase in the repo rate",
    "Two consecutive scheduled meetings without a rate increase."],
  ["Repo rate raised by 0.50 points or more at 1 meeting",
    "A rate hike of at least 0.50 percentage points at one meeting."],
  ["Repo rate at 6.00% or higher",
    "A policy rate of at least 6.00%."],
]);

function label(value, fallback) {
  if (typeof value !== 'string' || !value.trim() || restricted(value)) return fallback;
  return shortCopy.get(value) || value.replace(/\s+/g, ' ').trim();
}

function checkDate(day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) ||
      new Date(day).toISOString().slice(0, 10) !== day) throw Error('Invalid date ' + day);
  return day;
}

const states = {
  met: 'met', not_met: 'not met', not_measurable_yet: 'pending data',
  reached: 'reached', not_reached: 'not reached', holding: 'holding',
};

function prepare(exposure, read) {
  let through = '';
  const cards = Object.entries(exposure).map(([id, symbols]) => {
    if (!/^[a-z0-9-]+$/.test(id)) throw Error('Invalid event ID');
    const { title, status, history, numeric_criteria, id: key } = read(id);
    if (key !== id || !history.length || history.at(-1).status !== status) {
      throw Error('Inconsistent event history for ' + id);
    }
    const items = numeric_criteria.items;
    const measures = items.map((item, i) => restricted(item.series) ?
      'Condition ' + (i + 1) : label(item.measure, 'Condition ' + (i + 1)));
    const changes = [];
    for (const [i, row] of history.entries()) {
      const day = checkDate(row.date);
      if (day > through) through = day;
      if (!['open', 'worsened', 'resolved'].includes(row.status) ||
          (i && day < history[i - 1].date)) throw Error('Invalid history for ' + id);
      if (!i) continue; // The first record establishes the baseline.
      const before = history[i - 1].status;
      const c = row.criteria_change;
      const changed = c && c.from !== c.to;
      if (before === row.status && !changed) continue;
      if (changed && (!Number.isInteger(c.item) || !items[c.item] ||
          !Object.hasOwn(states, c.from) || !Object.hasOwn(states, c.to))) {
        throw Error('Unknown criterion or state for ' + id);
      }
      const condition = changed ? {
        item: c.item,
        measure: measures[c.item], from: states[c.from], to: states[c.to],
      } : null;
      const source = [c?.doc, ...(row.sources || [])].find(official);
      changes.push({ day, before, after: row.status, condition, source });
    }
    const remaining = measures.flatMap((measure, i) =>
      items[i].side === 'resolved' && items[i].state !== 'met' ? [{ item: i, measure }] : []);
    return {
      title: label(title, 'Event risk update'), symbols, changes,
      remaining: status === 'resolved' ? [] : remaining,
    };
  });
  if (!through) throw Error('No linked events');
  return { through, cards };
}

// Replay from an exclusive date through the latest available snapshot.
function preview(feed, input, since) {
  checkDate(since);
  const symbols = [...new Set(input.toUpperCase().split(/[\s,]+/).filter(Boolean))];
  const covered = new Set(feed.cards.flatMap(card => card.symbols));
  const unknown = symbols.filter(s => !covered.has(s));
  const messages = [];
  for (const card of feed.cards) {
    const matches = symbols.filter(s => card.symbols.includes(s));
    if (!matches.length) continue;
    const changes = card.changes.filter(c => c.day > since);
    if (!changes.length) continue;
    const trail = [changes[0].before];
    for (const c of changes) if (c.before !== c.after) trail.push(c.after);
    const status = trail.length > 1 ? trail.join(' → ') : trail[0] + ' · conditions changed';
    const sources = [...new Set(changes.map(c => c.source).filter(Boolean))];
    messages.push({
      subject: matches.join(', ') + ' — ' + card.title,
      status,
      title: card.title, changes, remaining: card.remaining, sources,
      needsReview: changes.some(c => !c.source),
      date: changes.at(-1).day,
    });
  }
  messages.sort((a, b) => b.date.localeCompare(a.date));
  return { symbols, unknown, messages };
}

if (typeof module !== 'undefined') module.exports = { prepare, preview };
