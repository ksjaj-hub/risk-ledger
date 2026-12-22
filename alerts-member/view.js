'use strict';

const el = id => document.getElementById(id);
const input = el('symbols');
const date = el('date');
const mail = el('mail');
const feed = window.feed;

function append(parent, tag, text, className = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  parent.append(node);
  return node;
}

function formatDate(day) {
  return new Date(day).toLocaleDateString('en-US', {
    month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
  });
}

function show(message, selected) {
  for (const button of el('inbox').children) {
    button.setAttribute('aria-pressed', button === selected);
  }
  el('review').hidden = !message.needsReview;
  el('copy').hidden = false;
  el('copy').textContent = 'Copy text';
  mail.replaceChildren();
  append(mail, 'h3', message.subject);
  append(mail, 'p', 'AFMX  ·  ' + formatDate(message.date), 'meta');
  append(mail, 'p', message.status[0].toUpperCase() + message.status.slice(1), 'state');

  append(mail, 'h4', 'What changed');

  for (const change of message.changes) {
    const c = change.condition;
    const block = append(mail, 'div', '', 'change');
    const transition = c ? c.from + ' → ' + c.to : change.before + ' → ' + change.after;
    append(block, 'b', formatDate(change.day) + ' · ' + transition);
    if (c) {
      const position = message.remaining.findIndex(r => r.item === c.item);
      append(block, 'p', position !== -1 ?
        'See remaining condition ' + (position + 1) + ' below.' : c.measure);
    }
  }
  append(mail, 'h4', 'Still needed for resolution');
  if (!message.remaining.length) {
    append(mail, 'p', message.changes.at(-1).after === 'resolved' ?
      'None. This event is resolved.' : 'No outstanding criteria recorded.');
  }
  if (message.remaining.length) {
    const list = append(mail, 'ol', '');
    for (const r of message.remaining) append(list, 'li', r.measure);
  }
  if (message.sources.length) append(mail, 'h4', 'Sources');
  message.sources.forEach((url, i) => {
    const name = new URL(url).hostname.replace(/^www\./, '');
    const link = append(mail, 'a', name + (message.sources.length > 1 ? ' · ' + (i + 1) : ''));
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  });
  append(mail, 'p', 'Not investment advice. AFMX reports recorded event conditions; it does not ' +
    'recommend buying or selling any security.', 'foot');
  append(mail, 'p', 'Unsubscribe or change tickers: link added before any email is sent.', 'foot');
}

function update() {
  const { symbols, unknown, messages } = preview(feed, input.value, date.value);
  el('warning').hidden = !unknown.length;
  el('warning').textContent = 'No event mapping for ' + unknown.join(', ') + '.';
  el('count').textContent = messages.length + (messages.length === 1 ? ' email' : ' emails');
  const inbox = el('inbox');
  inbox.replaceChildren();
  for (const message of messages) {
    const button = append(inbox, 'button', message.subject);
    append(button, 'span', formatDate(message.date) + ' · ' + message.changes.at(-1).after);
    button.onclick = () => show(message, button);
  }
  if (messages.length) {
    show(messages[0], inbox.firstElementChild);
  } else {
    el('review').hidden = el('copy').hidden = true;
    mail.textContent = symbols.length === unknown.length ?
      'Select a supported ticker to preview changes.' :
      'No recorded risk changes for the mapped tickers in this period. No email.';
  }
}

function markSelection() {
  const symbols = input.value.toUpperCase().split(/[\s,]+/);
  for (const button of el('supported').children) {
    button.setAttribute('aria-pressed', symbols.includes(button.textContent));
  }
  document.querySelector('.stage').hidden = true;
  for (const id of ['inbox', 'count', 'warning']) el(id).hidden = true;
}

if (feed) {
  el('intro').textContent = 'Ledger through ' + formatDate(feed.through) +
    '. Current ticker links and conditions apply. No email is sent.';
  date.max = feed.through;
  date.value = new Date(Date.parse(feed.through) - 7 * 86400000).toISOString().slice(0, 10);
  const tickers = [...new Set(feed.cards.flatMap(card => card.symbols))].sort();
  el('coverage').textContent = 'Browse ' + tickers.length + ' mapped tickers';
  for (const ticker of tickers) {
    const button = append(el('supported'), 'button', ticker);
    button.type = 'button';
    button.onclick = () => {
      const set = new Set(input.value.toUpperCase().split(/[\s,]+/).filter(Boolean));
      if (!set.delete(ticker)) set.add(ticker);
      input.value = [...set].join(', ');
      markSelection();
    };
  }
  el('filters').oninput = markSelection;
  el('filters').onsubmit = event => {
    event.preventDefault();
    document.querySelector('.stage').hidden = el('inbox').hidden = el('count').hidden = false;
    update();
  };
  el('copy').onclick = async () => {
    const links = [...mail.querySelectorAll('a')].map(a => a.href);
    try {
      await navigator.clipboard.writeText([mail.innerText, ...links].join('\n'));
      el('copy').textContent = 'Copied';
    } catch {
      el('copy').textContent = 'Select text to copy';
    }
  };
  el('workspace').hidden = false;
  markSelection();
  el('filters').requestSubmit();
}
