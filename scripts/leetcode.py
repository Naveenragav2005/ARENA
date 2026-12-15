#!/usr/bin/env python3
"""Fetch public LeetCode stats for one username and write them to leetcode.json.

Uses only the public profile, so no password or login is needed.
Usage: python3 scripts/leetcode.py <username> [output path]
"""
import json
import sys
import time
import urllib.request

QUERY = """
query arena($u: String!) {
  allQuestionsCount { difficulty count }
  matchedUser(username: $u) {
    username
    profile { ranking realName userAvatar }
    submitStatsGlobal { acSubmissionNum { difficulty count submissions } }
    userCalendar { streak totalActiveDays submissionCalendar }
  }
  userContestRanking(username: $u) { rating attendedContestsCount globalRanking topPercentage }
  recentAcSubmissionList(username: $u, limit: 15) { title titleSlug timestamp }
}
"""


def fetch(user):
    body = json.dumps({"query": QUERY, "variables": {"u": user}, "operationName": "arena"}).encode()
    req = urllib.request.Request(
        "https://leetcode.com/graphql/",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Referer": "https://leetcode.com/u/%s/" % user,
            "User-Agent": "Mozilla/5.0 (compatible; arena-tracker)",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    user = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else "leetcode.json"
    raw = None
    for attempt in range(3):
        try:
            raw = fetch(user)
            break
        except Exception as e:  # network or HTTP error: retry, then give up
            print("attempt %d failed: %s" % (attempt + 1, e), file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    if raw is None:
        sys.exit(1)
    d = raw.get("data") or {}
    u = d.get("matchedUser")
    if not u:
        print("no such LeetCode user, or LeetCode returned an error: %s" % raw.get("errors"), file=sys.stderr)
        sys.exit(1)

    totals = {x["difficulty"]: x["count"] for x in d.get("allQuestionsCount") or []}
    solved = {x["difficulty"]: x["count"] for x in (u.get("submitStatsGlobal") or {}).get("acSubmissionNum") or []}
    cal = u.get("userCalendar") or {}
    try:
        days = json.loads(cal.get("submissionCalendar") or "{}")
    except ValueError:
        days = {}
    # keep the calendar as YYYY-MM-DD (UTC) -> submissions
    calendar = {}
    for ts, n in days.items():
        k = time.strftime("%Y-%m-%d", time.gmtime(int(ts)))
        calendar[k] = calendar.get(k, 0) + int(n)
    contest = d.get("userContestRanking") or None
    prof = u.get("profile") or {}

    data = {
        "user": u.get("username") or user,
        "fetched": int(time.time()),
        "ranking": prof.get("ranking"),
        "solved": {k: solved.get(k, 0) for k in ("All", "Easy", "Medium", "Hard")},
        "total": {k: totals.get(k, 0) for k in ("All", "Easy", "Medium", "Hard")},
        "streak": cal.get("streak") or 0,
        "activeDays": cal.get("totalActiveDays") or 0,
        "calendar": dict(sorted(calendar.items())),
        "contest": None
        if not contest or not contest.get("attendedContestsCount")
        else {
            "rating": round(contest.get("rating") or 0),
            "attended": contest.get("attendedContestsCount"),
            "globalRanking": contest.get("globalRanking"),
            "topPercentage": contest.get("topPercentage"),
        },
        "recent": [
            {"t": x["title"], "s": x["titleSlug"], "at": int(x["timestamp"])}
            for x in d.get("recentAcSubmissionList") or []
        ],
    }
    with open(out, "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    print("wrote %s: %d solved" % (out, data["solved"]["All"]))


if __name__ == "__main__":
    main()
