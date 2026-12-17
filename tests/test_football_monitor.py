import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import requests

from app import create_app, load_config
from rules import build_dashboard_data
from sports_service import FootballDataService, SportsDataError, normalize_espn_event


def make_event(state="pre", completed=False, home_score="0", away_score="0"):
    return {
        "id": "event-1",
        "date": "2026-12-17T18:00:00Z",
        "name": "Away FC at Home FC",
        "competitions": [
            {
                "status": {
                    "type": {
                        "state": state,
                        "completed": completed,
                        "shortDetail": "Scheduled" if state == "pre" else "Full Time",
                    }
                },
                "competitors": [
                    {
                        "homeAway": "away",
                        "score": away_score,
                        "team": {"id": "20", "displayName": "Away FC", "abbreviation": "AWY"},
                    },
                    {
                        "homeAway": "home",
                        "score": home_score,
                        "team": {"id": "10", "displayName": "Home FC", "abbreviation": "HOM"},
                    },
                ],
            }
        ],
    }


class FootballMonitorTests(unittest.TestCase):
    def setUp(self):
        self.league = {"sport": "soccer", "shortcut": "eng.1", "name": "English Premier League"}

    def test_scheduled_zero_scores_are_not_shown_as_a_result(self):
        result = normalize_espn_event(make_event(), self.league)

        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "scheduled")
        self.assertIsNone(result["score"])
        self.assertEqual((result["home_team"], result["away_team"]), ("Home FC", "Away FC"))

    def test_live_and_completed_statuses_use_espn_status_and_scores(self):
        live = normalize_espn_event(make_event(state="in", home_score="1", away_score="0"), self.league)
        finished = normalize_espn_event(
            make_event(state="post", completed=True, home_score="2", away_score="1"),
            self.league,
        )

        self.assertEqual((live["status"], live["score"]), ("live", [1, 0]))
        self.assertEqual((finished["status"], finished["score"]), ("finished", [2, 1]))

    def test_missing_teams_are_skipped_not_fabricated(self):
        event = make_event()
        event["competitions"][0]["competitors"] = []

        self.assertIsNone(normalize_espn_event(event, self.league))

    def test_cache_is_used_unless_refresh_is_forced(self):
        config = load_config()
        config["app"]["recent_results_days"] = 1
        service = FootballDataService(config)
        with patch.object(service, "_scoreboard_events", return_value=[]) as fetch:
            service.get_league_data(self.league)
            service.get_league_data(self.league)
            self.assertEqual(fetch.call_count, 2)

            service.get_league_data(self.league, force=True)

        self.assertEqual(fetch.call_count, 4)

    def test_empty_event_lists_are_valid_and_timeout_is_reported(self):
        config = load_config()
        config["app"]["recent_results_days"] = 0
        service = FootballDataService(config)
        with patch.object(service, "_scoreboard_events", return_value=[]):
            self.assertEqual(service.get_league_data(self.league)["matches"], [])

        with patch("sports_service.requests.get", side_effect=requests.Timeout):
            with self.assertRaisesRegex(SportsDataError, "timed out"):
                service._scoreboard_events("https://example.test/scoreboard", "Example League")

    def test_invalid_scoreboard_shape_is_reported(self):
        config = load_config()
        service = FootballDataService(config)
        response = Mock()
        response.json.return_value = {"events": "not-a-list"}
        response.raise_for_status.return_value = None

        with patch("sports_service.requests.get", return_value=response):
            with self.assertRaisesRegex(SportsDataError, "unexpected scoreboard format"):
                service._scoreboard_events("https://example.test/scoreboard", "Example League")

    def test_favourite_summary_only_uses_returned_fixtures(self):
        source_data = {
            "matches": [
                {
                    "id": "1", "status": "scheduled", "start": "2026-12-18T12:00:00+00:00",
                    "home_id": "10", "away_id": "20", "home_team": "Home FC", "away_team": "Away FC",
                    "home_short": "Home", "away_short": "Away", "score": None, "competition": "Example League",
                }
            ],
            "standings": [],
            "checked_at": datetime(2026, 12, 17, tzinfo=timezone.utc).isoformat(),
            "upstream_updated_at": None,
            "source_name": "ESPN",
            "attribution_url": "https://www.espn.com/soccer/",
        }

        result = build_dashboard_data(self.league, source_data, {"20"})

        self.assertIn("1 fixture(s) involving your saved teams", result["summary"])
        self.assertIn("saved teams", result["highlights"][0])


class FakeService:
    def __init__(self, fail=False):
        self.fail = fail

    def get_league_data(self, league, force=False):
        if self.fail:
            raise SportsDataError("Test source error.")
        return {
            "matches": [], "standings": [], "checked_at": "2026-12-17T12:00:00+00:00",
            "upstream_updated_at": None, "source_name": "ESPN",
        }


class DashboardRouteTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()

    def test_dashboard_returns_data_for_configured_league(self):
        client = create_app(FakeService(), self.config).test_client()

        response = client.get("/api/dashboard?league=eng.1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["league"]["shortcut"], "eng.1")
        self.assertEqual(response.get_json()["source_name"], "ESPN")

    def test_dashboard_rejects_unconfigured_league(self):
        client = create_app(FakeService(), self.config).test_client()

        response = client.get("/api/dashboard?league=not-a-league")

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())

    def test_dashboard_surfaces_provider_error(self):
        client = create_app(FakeService(fail=True), self.config).test_client()

        response = client.get("/api/dashboard?league=eng.1")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.get_json()["error"], "Test source error.")


if __name__ == "__main__":
    unittest.main()
