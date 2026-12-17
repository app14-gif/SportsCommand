"""Command-line football monitor that writes the original workshop report."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from app import ROOT, load_config
from sports_service import FootballDataService, SportsDataError

logger = logging.getLogger(__name__)


def generate_report() -> Path:
    config = load_config()
    service = FootballDataService(config)
    report_lines = [
        "TOUCHLINE FOOTBALL REPORT",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Source: {config['data_source']['name']}",
        "",
    ]
    for league in config["leagues"]:
        data = service.get_league_data(league)
        live = [match for match in data["matches"] if match["status"] == "live"]
        upcoming = [match for match in data["matches"] if match["status"] == "scheduled"]
        results = [match for match in data["matches"] if match["status"] == "finished"]
        report_lines.extend([
            league["name"],
            f"Data checked: {data['checked_at']}",
            f"Fixtures loaded: {len(data['matches'])}",
            f"Live: {len(live)} | Scheduled: {len(upcoming)} | Completed: {len(results)}",
        ])
        if live:
            for match in live:
                score = match["score"]
                report_lines.append(
                    f"  IN PROGRESS {match['home_team']} {score[0]}-{score[1]} {match['away_team']}"
                )
        else:
            report_lines.append("  No matches are confirmed in progress by the available source data.")
        if data["standings"]:
            report_lines.append("Top of table:")
            for row in data["standings"][:5]:
                report_lines.append(f"  {row['rank']}. {row['team']} — {row['points']} pts")
        else:
            report_lines.append("Standings are not provided by the ESPN scoreboard.")
        report_lines.append("")

    output = ROOT / "football_report.txt"
    output.write_text("\n".join(report_lines), encoding="utf-8")
    logger.info("Wrote football report to %s", output)
    return output


if __name__ == "__main__":
    try:
        print(f"Report written to {generate_report()}")
    except SportsDataError:
        logger.exception("Football report generation failed")
        raise
