# SportsCommand — Touchline Football Command Centre

Sports Command Centre: a beginner-friendly football monitor and dark browser dashboard built with Python, Flask, HTML, CSS and JavaScript. The dashboard reads real match data from the ESPN football scoreboard endpoints and does not add sample fixtures or scores.

## What it includes

- Flask dashboard with **My Sports**, **Live Now**, **Coming Up**, **Latest Results**, **Standings** and **Explore** views.
- English Premier League and Scottish Premiership selection.
- Team search, browser-saved favourites, manual refresh and configurable automatic refresh.
- Status-based summaries using ESPN's scheduled, in-progress and completed states.
- A data freshness indicator and an explicit empty state when ESPN returns no events.
- The original workshop outputs: `football_monitor.py`, `config.json`, `football_report.txt`, `automation.log`, `test_results.txt` and this `README.md`.

The ESPN scoreboard does not provide league tables in the responses used here, so the standings view says so instead of showing invented standings. Scheduled events can contain placeholder zero scores; the app hides scores unless ESPN marks an event in progress or completed.

## Run locally

The project uses Python 3.13 in a workspace virtual environment.

1. Open a terminal in this project folder.
2. Activate the environment in PowerShell:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

3. If dependencies are not installed:

   ```powershell
   pip install -r requirements.txt
   ```

4. Start the dashboard:

   ```powershell
   python app.py
   ```

5. Open `http://127.0.0.1:5000` in a browser. Stop the local server with Ctrl+C.

## Workshop commands

Generate `football_report.txt` from current ESPN scoreboard data:

```powershell
python football_monitor.py
```

Run the automated tests:

```powershell
python -m unittest discover -s tests -v
```

The app and report monitor record API requests and errors in `automation.log`; logs do not include request headers or response bodies.

## Data source and configuration

`config.json` selects the two scoreboard URLs:

- `https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard`
- `https://site.api.espn.com/apis/site/v2/sports/soccer/sco.1/scoreboard`

The endpoints responded without an API key during implementation checks. The ESPN response provides match names, kickoff times, scores and explicit event status. The app also requests each of the previous seven calendar days individually to include recent results; ESPN returned HTTP 400 for a date-range query in our check. Each league's results are cached briefly, and the refresh interval can be set in the dashboard.

These are public ESPN site endpoints, not a separately documented developer API. ESPN may change their format or availability; the app reports request and response errors rather than substituting made-up data. Standings and player profiles are not supplied by these scoreboard requests.
