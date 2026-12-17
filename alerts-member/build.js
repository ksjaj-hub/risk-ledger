// Run with Node 18+ from a checkout. The generated file stays local.
const fs = require('node:fs');
const path = require('node:path');
const { prepare } = require('./alerts');

function read(file) {
  return JSON.parse(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'));
}

const { exposure } = read('aids/reading.json');
const feed = prepare(exposure, id => read('events/' + id + '.json'));
fs.writeFileSync(path.join(__dirname, 'data.js'), 'window.feed = ' + JSON.stringify(feed) + ';\n');
console.log('Prepared ' + feed.cards.length + ' linked events through ' + feed.through);
