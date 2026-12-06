// Fetches the current public API key that page.spordle.com sends, by opening the
// site in your installed Google Chrome (a normal window, so it passes the site's
// bot check). Needs: npm install (once, in this folder).
// Usage: node get_key.js   -> prints the key; then SPORDLE_KEY=<key> python3 build.py
const { chromium } = require('playwright-core');
const { spawn } = require('child_process');
const os = require('os'), path = require('path'), fs = require('fs');
(async () => {
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'spordle-'));
  const chrome = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    ['--remote-debugging-port=9333', `--user-data-dir=${prof}`, '--no-first-run', 'about:blank'], { stdio: 'ignore' });
  await new Promise(r => setTimeout(r, 3000));
  let key = null;
  try {
    const b = await chromium.connectOverCDP('http://127.0.0.1:9333');
    const p = await b.contexts()[0].newPage();
    p.on('request', r => { const a = r.headers()['authorization']; if (!key && a && a.startsWith('API-Key ')) key = a.slice(8); });
    await p.goto('https://page.spordle.com/ligue-hockey-grand-montreal/teams/221923?tab=schedule', { timeout: 60000 });
    for (let i = 0; i < 30 && !key; i++) await p.waitForTimeout(1000);
  } finally { chrome.kill(); }
  if (!key) { console.error('No key seen. Open the site once in Chrome and retry.'); process.exit(1); }
  console.log(key);
  process.exit(0);
})();
