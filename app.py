"""Flask web application for the Touchline football dashboard."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request

from rules import build_dashboard_data
from sports_service import FootballDataService, SportsDataError

ROOT = Path(__file__).resolve().parent


def load_config(path: Path = ROOT / "config.json") -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as file:
            config = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to load configuration from {path}: {exc}") from exc
    if not config.get("leagues"):
        raise RuntimeError("Configuration must include at least one football league.")
    return config


def create_app(data_service: FootballDataService | None = None, config: dict[str, Any] | None = None) -> Flask:
    config = config or load_config()
    app = Flask(__name__)
    app.config["TOUCHLINE_CONFIG"] = config
    service = data_service or FootballDataService(config)

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            title=config["app"]["title"],
            leagues=config["leagues"],
            refresh_interval=config["app"]["refresh_interval_seconds"],
            source_name=config["data_source"]["name"],
            source_url=config["data_source"]["attribution_url"],
        )

    @app.get("/api/dashboard")
    def dashboard():
        shortcut = request.args.get("league", config["leagues"][0]["shortcut"])
        league = next((item for item in config["leagues"] if item["shortcut"] == shortcut), None)
        if league is None:
            return jsonify({"error": "Choose a competition from the available list."}), 400

        try:
            source_data = service.get_league_data(league, force=request.args.get("refresh") == "1")
        except SportsDataError as exc:
            return jsonify({"error": str(exc), "league": league["name"]}), 502

        favourites = {
            item.strip()
            for item in request.args.get("favourites", "").split(",")
            if item.strip()
        }
        return jsonify(build_dashboard_data(league, source_data, favourites))

    return app


def configure_logging() -> None:
    logging.basicConfig(
        filename=ROOT / "automation.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


configure_logging()
app = create_app()


if __name__ == "__main__":
    app.run(debug=False)
