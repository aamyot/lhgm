#!/usr/bin/python3
"""Rebuild the player-stats page (LHGM) from Spordle's public API.

Usage:
    python3 build.py                         # default league, writes index.html next to this file
    python3 build.py 198707 site/index.html  # any league schedule id, any output path
    SPORDLE_KEY=... python3 build.py         # if the site's API key has changed
    python3 build.py --landing _site         # after building each league in leagues.txt to _site/<id>/

Counts league-season games only (the U15 AA schedule), so tournaments and
exhibitions are left out. Standard library only, no installs needed.
"""

import json, os, sys, collections, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SCHEDULE_ID = 198707  # LHGM "Under 15 AA" league schedule, 2026-27
API = "https://pub-api.play.spordle.com/api/sp"
# Public key the page.spordle.com website sends with every request.
# If requests start failing with "Invalid Permissions", run: node get_key.js
KEY = os.environ.get("SPORDLE_KEY") or "f08ed9064e3cdc382e6abb305ff543d0150fb52f"
HEADERS = {
    "authorization": f"API-Key {KEY}",
    "referer": "https://page.spordle.com/",
    "x-page-type": "LEAGUE",
    "accept": "application/json",
    "user-agent": "Mozilla/5.0",
}


def get(path, **params):
    url = f"{API}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(
            {
                k: json.dumps(v) if not isinstance(v, str) else v
                for k, v in params.items()
            }
        )
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        if "Permissions" in body:
            sys.exit(
                "Spordle refused the API key. Run `node get_key.js` to fetch the current one, "
                "then: SPORDLE_KEY=<key> python3 build.py"
            )
        raise


def team_name(s):
    keep = {"E.H.L.", "C.H.A.", "W.L.L.V.", "TGV"}
    return " ".join(w if w in keep else w.title() for w in s.split())


def main():
    schedule_id = (
        int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else DEFAULT_SCHEDULE_ID
    )
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "index.html"
    print(f"Fetching schedule {schedule_id}...")
    sched = get(
        "games",
        filter={
            "where": {"scheduleId": schedule_id},
            "include": ["awayTeam", "homeTeam", "category", "office"],
            "order": "startTime ASC",
        },
    )
    if not sched:
        sys.exit(f"No games found for league schedule {schedule_id}.")
    first = sched[0]
    category = (
        (first.get("category") or {}).get("name")
        or first.get("division")
        or f"League {schedule_id}"
    )
    office = (
        ((first.get("office") or {}).get("name") or "")
        .title()
        .replace(" De ", " de ")
        .replace(" Du ", " du ")
    )
    season = (first.get("seasonId") or "").replace("-", "–")
    now = datetime.now(timezone.utc).isoformat()
    played = [
        g
        for g in sched
        if g.get("score") and g["startTime"] < now and g["status"] != "Cancelled"
    ]
    played.sort(key=lambda g: g["startTime"])
    print(
        f"{len(played)} games played of {len(sched)} scheduled. Fetching game sheets..."
    )

    def fetch(g):
        i = g["id"]
        return (
            i,
            get(f"games/{i}/boxScore"),
            get(f"games/{i}/gameStats"),
            get(f"games/{i}/lineups"),
        )

    with ThreadPoolExecutor(8) as ex:
        sheets = {i: (b, st, lu) for i, b, st, lu in ex.map(fetch, played)}

    names = {}
    for g in sched:
        names[g["homeTeamId"]] = g["homeTeam"]["name"]
        names[g["awayTeamId"]] = g["awayTeam"]["name"]
    teams = sorted(names, key=lambda t: names[t])
    ti = {t: k for k, t in enumerate(teams)}
    tgp = collections.Counter()
    gm = []
    for k, g in enumerate(played):
        s = g["score"]
        h, a = g["homeTeamId"], g["awayTeamId"]
        gm.append([g["date"], ti[h], ti[a], s.get(str(h), 0), s.get(str(a), 0)])
        tgp[h] += 1
        tgp[a] += 1

    # ---- skaters: anyone with a skater stat line or a suspension on a game sheet
    P, goalie_ids, warnings = {}, set(), []
    for k, g in enumerate(played):
        box, stats, lineups = sheets[g["id"]]
        for x in stats:
            key = (x["teamId"], x["participantId"])
            if x["type"] == "Goalie":
                goalie_ids.add(key)
                continue
            P.setdefault(
                key, {"n": x["participant"]["fullName"].title(), "aff": 0, "log": {}}
            )["log"][k] = [0, 0, ""]
        for tm, people in lineups.items():
            for p in people:
                key = (int(tm), p["participantId"])
                is_player = any(
                    pos in ("F", "C", "D", "LW", "RW", "W", "G")
                    for pos in (p.get("positions") or [])
                )
                if p.get("isAffiliate") and key in P:
                    P[key]["aff"] = 1
                if p.get("suspension") and is_player and key not in goalie_ids:
                    P.setdefault(
                        key,
                        {
                            "n": p["participant"]["fullName"].title(),
                            "aff": int(bool(p.get("isAffiliate"))),
                            "log": {},
                        },
                    )["log"][k] = [0, 0, "S"]
        goals_for = collections.Counter()
        for x in box["goals"]:
            goals_for[x["teamId"]] += 1
            for role, p in [(0, x["participant"])] + [(1, a) for a in x["assists"]]:
                key = (x["teamId"], p["participantId"])
                P.setdefault(key, {"n": p["fullName"].title(), "aff": 0, "log": {}})[
                    "log"
                ].setdefault(k, [0, 0, ""])[role] += 1
                if p.get("isAffiliate"):
                    P[key]["aff"] = 1
        for t, v in g["score"].items():
            if goals_for[int(t)] != v:
                warnings.append(
                    f"game {g['id']}: scoring summary has {goals_for[int(t)]} goals for {names[int(t)]}, final score says {v}"
                )

    rows = []
    for (tm, pid), v in P.items():
        L = v["log"]
        rows.append(
            [
                ti[tm],
                0,
                v["n"],
                sum(x[0] for x in L.values()),
                sum(x[1] for x in L.values()),
                v["aff"],
                sum(1 for x in L.values() if x[2] == ""),
                [[k, x[0], x[1], x[2]] for k, x in sorted(L.items())],
            ]
        )

    # ---- goalies: anyone who played minutes or got a decision
    G = {}
    for k, g in enumerate(played):
        for x in sheets[g["id"]][1]:
            if x["type"] != "Goalie" or not (
                (x.get("minutesPlayed") or 0) > 0 or x.get("result")
            ):
                continue
            r = G.setdefault(
                (x["teamId"], x["participantId"]),
                {
                    "n": x["participant"]["fullName"].title(),
                    "w": 0,
                    "l": 0,
                    "t": 0,
                    "ga": 0,
                    "so": 0,
                    "min": 0,
                    "log": [],
                },
            )
            ga, m = x.get("goalAgainst") or 0, x.get("minutesPlayed") or 0
            r["ga"] += ga
            r["min"] += m
            if x.get("result"):
                r[x["result"][0]] += 1
            if x.get("shutout"):
                r["so"] += 1
            r["log"].append(
                [
                    k,
                    ga,
                    (x.get("result") or "-")[0].upper(),
                    round(m),
                    1 if x.get("shutout") else 0,
                ]
            )
    goalies = [
        [
            ti[tm],
            0,
            r["n"],
            len(r["log"]),
            r["w"],
            r["l"],
            r["t"],
            r["ga"],
            r["so"],
            round(r["min"]),
            r["log"],
        ]
        for (tm, pid), r in G.items()
    ]
    goalies.sort(key=lambda r: r[7] / r[3])

    data = {
        "teams": [[team_name(names[t]), tgp[t]] for t in teams],
        "rows": rows,
        "goalies": goalies,
        "gm": gm,
        "games": len(played),
    }
    last = (
        datetime.strptime(played[-1]["date"], "%Y-%m-%d") if played else datetime.now()
    )
    asof = f"{last:%b} {last.day}, {last.year}"
    html = (HERE / "template.html").read_text()
    html = html.replace(
        "__DATA__",
        json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace(
            "</", "<\\/"
        ),
    )
    html = html.replace("__ASOF__", asof)
    html = (
        html.replace("__CATEGORY__", category)
        .replace("__OFFICE__", office)
        .replace("__SEASON__", season)
        .replace("__LEAGUE_ID__", str(schedule_id))
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    # Sidecar for the league selector: the workflow merges these into leagues.json.
    top = max((r[3] + r[4] for r in rows), default=0)
    leaders = [
        [r[2], data["teams"][r[0]][0]] for r in rows if top and r[3] + r[4] == top
    ]
    league = {
        "id": schedule_id,
        "name": category,
        "season": season,
        "office": office,
        "games": len(played),
        "scheduled": len(sched),
        "teams": len(teams),
        "asof": asof,
        "top": top,
        "leaders": sorted(leaders),
    }
    (out.parent / "league.json").write_text(json.dumps(league, ensure_ascii=False))
    for w in warnings:
        print("WARNING:", w)
    print(
        f"Wrote {out} ({category}): {len(rows)} skaters, {len(goalies)} goalies, {len(played)} games through {asof}."
    )


def landing(site):
    """Write the site's landing page and leagues.json from each league's league.json, in leagues.txt order."""
    site = Path(site)
    ids = [
        l.split()[0]
        for l in (HERE / "leagues.txt").read_text().splitlines()
        if l.strip() and l.split()[0].isdigit()
    ]
    leagues = [json.loads((site / i / "league.json").read_text()) for i in ids]
    (site / "leagues.json").write_text(json.dumps(leagues, ensure_ascii=False))
    html = (HERE / "landing.html").read_text()
    html = html.replace(
        "__LEAGUES__",
        json.dumps(leagues, separators=(",", ":"), ensure_ascii=False).replace(
            "</", "<\\/"
        ),
    )
    html = html.replace("__OFFICE__", leagues[0]["office"] if leagues else "")
    (site / "index.html").write_text(html)
    print(f"Wrote {site / 'index.html'}: {len(leagues)} leagues.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--landing"]:
        landing(sys.argv[2] if len(sys.argv) > 2 else HERE / "_site")
    else:
        main()
