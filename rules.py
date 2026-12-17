"""Small, transparent football highlight and summary rules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def build_dashboard_data(
    league: dict[str, Any],
    source_data: dict[str, Any],
    favourites: set[str] | None = None,
) -> dict[str, Any]:
    favourites = favourites or set()
    matches = source_data["matches"]
    live = [match for match in matches if match["status"] == "live"]
    upcoming = [match for match in matches if match["status"] == "scheduled"]
    results = [match for match in matches if match["status"] == "finished"]

    upcoming.sort(key=lambda match: match["start"] or "")
    results.sort(key=lambda match: match["start"] or "", reverse=True)

    highlights = []
    for match in live:
        score = match["score"]
        if score is not None:
            highlights.append(
                f"{match['home_short']} {score[0]}–{score[1]} {match['away_short']} is marked in progress."
            )
    fav_matches = [
        match for match in matches
        if match["home_id"] in favourites or match["away_id"] in favourites
    ]
    if fav_matches:
        highlights.insert(0, f"{len(fav_matches)} fixture(s) involve your saved teams.")
    if not highlights:
        highlights.append("No live football updates are available from the selected competition right now.")

    now = datetime.now(timezone.utc)
    next_match = next(
        (match for match in upcoming if match["start"] and datetime.fromisoformat(match["start"]) >= now),
        None,
    )
    if fav_matches:
        summary = f"{len(fav_matches)} fixture(s) involving your saved teams in {league['name']}."
    elif live:
        summary = f"{len(live)} match(es) currently marked in progress in {league['name']}."
    elif next_match:
        summary = f"Next scheduled match: {next_match['home_team']} vs {next_match['away_team']}."
    else:
        summary = f"No upcoming fixtures are currently listed for {league['name']}."

    return {
        "league": league,
        "matches": matches,
        "live": live,
        "upcoming": upcoming,
        "results": results,
        "standings": source_data["standings"],
        "highlights": highlights,
        "summary": summary,
        "checked_at": source_data["checked_at"],
        "upstream_updated_at": source_data.get("upstream_updated_at"),
        "source_name": source_data.get("source_name", ""),
        "attribution_url": source_data.get("attribution_url"),
    }
