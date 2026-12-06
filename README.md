# LHGM U15 AA player stats

Builds `index.html`: skater points, goalie records and per-player game logs for the
Ligue de hockey du Grand Montréal U15 AA league season (tournaments and exhibitions excluded).

## Regenerate

```sh
cd ~/src/github.com/aamyot/lhgm-u15aa
./build.py
```

Takes about 30 seconds and rewrites `index.html` with every game played so far.
It prints a WARNING if a game's scoring summary doesn't add up to its final score.

Run it as `./build.py` (or `/usr/bin/python3 build.py`): the asdf `python3` on this
machine can't make HTTPS connections because its openssl library is missing.

## Update the published page

GitHub Pages: `.github/workflows/pages.yml` runs `build.py` and publishes `index.html`
on every push to `main`, daily at 10:00 UTC, and on demand (Actions tab → "Run workflow").
One-time setup: repo Settings → Pages → Source: "GitHub Actions". If the API key changes,
add the new one as a repo secret named `SPORDLE_KEY`.

Claude artifact: ask Claude: "republish ~/src/github.com/aamyot/lhgm-u15aa/index.html to the U15 AA Player Stats artifact"
(https://claude.ai/artifact/RriP8zskFBtFJpZuQXmeWw).

## If Spordle refuses the key

The script uses the public API key the page.spordle.com website itself sends. If it
changes, the script says so. Then:

```sh
npm install           # once
node get_key.js       # opens Chrome briefly and prints the current key
SPORDLE_KEY=<key> ./build.py
```

Or paste the new key into `KEY` in `build.py`.

## Files

- `build.py`: fetches the data and writes `index.html` (Python standard library only)
- `template.html`: the page; data goes in at `__DATA__`, the date at `__ASOF__`
- `get_key.js`: fetches a fresh API key through Chrome
- `index.html`: the output

## Other seasons or divisions

Change `SCHEDULE_ID` in `build.py`. The 2026-27 U15 AA league schedule is `198707`.
