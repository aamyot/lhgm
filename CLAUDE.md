# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Static stats site for Ligue de hockey du Grand Montréal (LHGM) leagues: skater points, goalie records and per-player game logs, built from Spordle's public API. League-season games only (tournaments and exhibitions are separate schedules, so they're excluded by construction).

## Commands

```sh
./build.py                         # default league (198707, 2026-27 U15 AA) -> index.html
./build.py <schedule id>           # another league -> index.html
./build.py <schedule id> <out>     # any output path (CI writes _site/<id>/index.html)
./build.py --landing <site dir>    # landing page + leagues.json from <site dir>/<id>/league.json, leagues.txt order
```

- Run as `./build.py` or `/usr/bin/python3 build.py`, **not** a bare `python3`: the asdf Python on this machine has no working openssl, so HTTPS fails.
- A build takes ~30s and hits the live API. There are no tests or linter; verify by running a build and opening the output. A `WARNING:` line means a game's scoring summary doesn't match its final score (a data issue on Spordle's side, not a bug).
- `index.html` and its `league.json` sidecar are gitignored build artifacts. Never commit them.
- If Spordle rejects the API key ("Invalid Permissions"): `npm install` once, then `node get_key.js` (drives Chrome via playwright-core to capture the key page.spordle.com sends), then `SPORDLE_KEY=<key> ./build.py`, or update `KEY` in `build.py`.

## Architecture

`build.py` (standard library only, keep it that way) fetches and aggregates; `template.html` is a self-contained league page (inline CSS/JS) that renders everything client-side. `landing.html` is the site's root page, rendered the same way from the `__LEAGUES__` summaries.

**Data flow in `build.py`:** fetch the schedule's games (`games` with `scheduleId` filter) → keep games with a score, in the past, not cancelled → fetch `boxScore`, `gameStats` and `lineups` for each, 8 in parallel → aggregate → substitute placeholders in `template.html` → write output.

Aggregation rules worth knowing:
- Players are keyed by `(teamId, participantId)`, so a player who appears for two teams gets two rows.
- Skater rows come from three sources: skater lines in `gameStats`, goals and assists in `boxScore`, and suspensions in `lineups` (a suspended game is logged with flag `"S"` and doesn't count toward GP).
- Goalies are listed only if they played minutes or got a decision.
- Affiliate players are flagged (`aff`).

**The build.py → template.html contract is positional arrays**, compacted to keep the page small. Changing a field means editing both sides together:
- `teams`: `[name, gamesPlayed]`, sorted by name; every other array refers to teams by index into this list.
- `gm` (played games): `[date, homeTeamIdx, awayTeamIdx, homeScore, awayScore]`; game logs refer to games by index into `gm`.
- `rows` (skaters): `[team, num, name, G, A, aff, GP, log]`, log entries `[gameIdx, G, A, flag]`.
- `goalies`: `[team, num, name, GP, W, L, T, GA, SO, minutes, log]`, log entries `[gameIdx, GA, decision, minutes, shutout]`.

Template placeholders: `__DATA__` (JSON, `</` escaped), `__ASOF__` (date of the last game played), `__CATEGORY__`, `__OFFICE__`, `__SEASON__`, `__LEAGUE_ID__`. `__CATEGORY__`, `__OFFICE__` and `__SEASON__` come from the first game's Spordle metadata. `team_name()` title-cases team names but keeps listed acronyms (`E.H.L.`, `C.H.A.`, ...) as they are. The template also gives special treatment to the team whose name starts with "Olympique" (`OLY`).

## Publishing

Each league page's "All leagues" link and League selector come from `leagues.json`, fetched at runtime from the site root (`../` from `/<id>/`). They stay hidden when the fetch fails, which is always the case for a local build and the Claude artifact. Each build writes a `league.json` summary (games, teams, top scorer...) next to its page; `--landing` merges them into `leagues.json` and the landing page, so the landing page's fields come from there.

`.github/workflows/pages.yml` builds one page per id in `leagues.txt` to `_site/<id>/index.html`, then runs `build.py --landing _site` for the root page and `leagues.json` (in `leagues.txt` order), and deploys to GitHub Pages. It runs on push to `main`, daily at 10:00 UTC, and on demand. A manual run with a new `league_id` test-builds it, then commits it to `leagues.txt` as `github-actions[bot]`. Expect that bot commit on `main` and pull before pushing. The optional repo secret `SPORDLE_KEY` overrides the built-in key.

A copy of the page is also published as a Claude artifact (see README for the link): it's republished from the locally built `index.html`.
