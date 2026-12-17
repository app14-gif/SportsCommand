"""ESPN scoreboard access and football match normalization."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import requests

logger = logging.getLogger(__name__)


class SportsDataError(Exception):
    """Raised when a configured football data source cannot be used."""


def parse_datetime(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _score_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def normalize_espn_event(event: dict[str, Any], league: dict[str, Any]) -> dict[str, Any] | None:
    competitions = event.get("competitions")
    if not isinstance(competitions, list) or not competitions or not isinstance(competitions[0], dict):
        return None

    competition = competitions[0]
    competitors = competition.get("competitors")
    if not isinstance(competitors, list):
        return None

    home = next(
        (item for item in competitors if isinstance(item, dict) and item.get("homeAway") == "home"),
        None,
    )
    away = next(
        (item for item in competitors if isinstance(item, dict) and item.get("homeAway") == "away"),
        None,
    )
    home_team = (home or {}).get("team") or {}
    away_team = (away or {}).get("team") or {}
    if not isinstance(home_team, dict) or not isinstance(away_team, dict):
        return None
    home_name = home_team.get("displayName") or home_team.get("name")
    away_name = away_team.get("displayName") or away_team.get("name")
    if not home_name or not away_name:
        return None

    status = competition.get("status") or event.get("status") or {}
    if not isinstance(status, dict):
        status = {}
    status_type = status.get("type") or {}
    if not isinstance(status_type, dict):
        status_type = {}
    state = status_type.get("state")
    completed = status_type.get("completed") is True
    if state == "post" or completed:
        match_status = "finished"
    elif state == "in":
        match_status = "live"
    else:
        match_status = "scheduled"

    score = None
    if match_status in {"live", "finished"}:
        home_score = _score_value(home.get("score"))
        away_score = _score_value(away.get("score"))
        if home_score is not None and away_score is not None:
            score = [home_score, away_score]

    start = parse_datetime(event.get("date"))
    return {
        "id": str(event.get("id") or ""),
        "competition": league["name"],
        "home_team": home_name,
        "away_team": away_name,
        "home_short": home_team.get("abbreviation") or home_team.get("shortDisplayName") or home_name,
        "away_short": away_team.get("abbreviation") or away_team.get("shortDisplayName") or away_name,
        "home_id": str(home_team.get("id") or home_name),
        "away_id": str(away_team.get("id") or away_name),
        "start": start.isoformat() if start else None,
        "start_display": start.strftime("%a %d %b, %H:%M UTC") if start else "Time unavailable",
        "status": match_status,
        "status_detail": status_type.get("shortDetail") or status_type.get("detail") or status_type.get("description"),
        "score": score,
        "group": None,
        "updated_at": None,
    }


class FootballDataService:
    def __init__(self, config: dict[str, Any]):
        self.base_url = config["data_source"]["base_url"].rstrip("/")
        self.timeout = config["app"]["request_timeout_seconds"]
        self.cache_seconds = config["app"]["cache_seconds"]
        self.recent_results_days = max(0, int(config["app"].get("recent_results_days", 7)))
        self.source_name = config["data_source"]["name"]
        self.attribution_url = config["data_source"]["attribution_url"]
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def _scoreboard_events(self, url: str, league_name: str) -> list[dict[str, Any]]:
        logger.info("Requesting %s scoreboard for %s", self.source_name, league_name)
        try:
            response = requests.get(
                url,
                headers={"Accept": "application/json", "User-Agent": "TouchlineFootballMonitor/1.0"},
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.Timeout as exc:
            logger.warning("%s scoreboard timed out for %s", self.source_name, league_name)
            raise SportsDataError(f"{self.source_name} scoreboard timed out. Try refreshing again.") from exc
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else "unknown"
            logger.warning("%s scoreboard returned HTTP %s for %s", self.source_name, status_code, league_name)
            raise SportsDataError(f"{self.source_name} scoreboard returned HTTP {status_code}.") from exc
        except requests.ConnectionError as exc:
            logger.warning("Could not connect to %s scoreboard for %s", self.source_name, league_name)
            raise SportsDataError(f"Could not reach the {self.source_name} scoreboard. Check your connection.") from exc
        except requests.exceptions.JSONDecodeError as exc:
            logger.warning("%s scoreboard returned invalid JSON for %s", self.source_name, league_name)
            raise SportsDataError(f"{self.source_name} returned data that could not be read.") from exc
        except requests.RequestException as exc:
            logger.warning("%s scoreboard request failed for %s", self.source_name, league_name)
            raise SportsDataError(f"Could not load the {self.source_name} scoreboard.") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
            logger.warning("%s scoreboard had an invalid response format for %s", self.source_name, league_name)
            raise SportsDataError(f"{self.source_name} returned an unexpected scoreboard format.")
        return [event for event in payload["events"] if isinstance(event, dict)]

    def get_league_data(self, league: dict[str, Any], force: bool = False) -> dict[str, Any]:
        shortcut = quote(league["shortcut"], safe="")
        cache_key = shortcut
        cached = self._cache.get(cache_key)
        now_monotonic = time.monotonic()
        if not force and cached and now_monotonic - cached[0] < self.cache_seconds:
            return cached[1]

        endpoint = f"{self.base_url}/{quote(league.get('sport', 'soccer'), safe='')}/{shortcut}/scoreboard"
        event_batches = [self._scoreboard_events(endpoint, league["name"])]
        today = datetime.now(timezone.utc).date()
        for days_ago in range(1, self.recent_results_days + 1):
            date = (today - timedelta(days=days_ago)).strftime("%Y%m%d")
            event_batches.append(
                self._scoreboard_events(f"{endpoint}?dates={date}", league["name"])
            )

        events_by_id: dict[str, dict[str, Any]] = {}
        for batch in event_batches:
            for event in batch:
                event_id = str(event.get("id") or f"{event.get('date')}:{event.get('name')}")
                events_by_id[event_id] = event

        matches = [
            match
            for event in events_by_id.values()
            if (match := normalize_espn_event(event, league)) is not None
        ]
        matches.sort(key=lambda match: match["start"] or "")
        data = {
            "matches": matches,
            "standings": [],
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "upstream_updated_at": None,
            "source_name": self.source_name,
            "attribution_url": self.attribution_url,
        }
        self._cache[cache_key] = (now_monotonic, data)
        logger.info("Loaded %s ESPN matches for %s", len(matches), league["name"])
        return data
