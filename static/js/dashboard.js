(() => {
  const $ = (selector) => document.querySelector(selector);
  const state = {
    data: null,
    view: "my-sports",
    favourites: new Set(JSON.parse(localStorage.getItem("touchline-favourites") || "[]")),
    refreshTimer: null,
    loading: false,
    refreshQueued: false
  };
  const viewCopy = {
    "my-sports": ["Your matchday", "A personal view of the competitions and teams you follow.", "Coming up", "Fixtures listed by the competition"],
    live: ["Live now", "Matches marked in progress by the data source.", "Live matches", "Current match status and score"],
    upcoming: ["Coming up", "Upcoming fixtures currently listed by the competition.", "Coming up", "Fixtures listed by the competition"],
    results: ["Latest results", "Recently completed matches returned by the source.", "Latest results", "Completed matches"],
    standings: ["Standings", "The current league table from the selected competition.", "League fixtures", "Competition schedule"],
    explore: ["Explore football", "Browse teams and fixtures covered by this data source.", "All fixtures", "Search fixture and team names"]
  };

  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
  const favQuery = () => [...state.favourites].join(",");
  const initials = (name) => {
    const words = String(name || "").trim().split(/\s+/).filter(Boolean);
    const meaningfulWords = words.filter((word) => !["1.", "AC", "AS", "FC", "RB", "SC", "SS", "SV", "TSG", "VFB"].includes(word.toUpperCase()));
    const nameParts = meaningfulWords.length ? meaningfulWords : words;
    if (nameParts.length < 2) return (nameParts[0] || "FC").slice(0, 2).toUpperCase();
    return nameParts.slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  };

  function setFreshness(text, kind = "") {
    const node = $("#freshness");
    node.className = `freshness ${kind}`.trim();
    node.lastElementChild.textContent = text;
  }

  function renderHighlights() {
    const highlights = state.data.highlights || [];
    $("#highlights").innerHTML = highlights.map((item, index) => `
      <article class="highlight-card">
        <span class="highlight-icon">${index === 0 && state.favourites.size ? "★" : "↗"}</span>
        <p>${escapeHtml(item)}</p>
      </article>`).join("");
  }

  function fixtureCard(match) {
    const hasScore = Array.isArray(match.score) && match.score.length === 2;
    const score = hasScore
      ? `${match.score[0]} – ${match.score[1]}`
      : match.status === "scheduled" ? "vs" : "Score unavailable";
    const status = match.status === "live" ? "live" : match.status === "finished" ? "finished" : "";
    const statusLabel = match.status === "live" ? "In progress" : match.status === "finished" ? "Full time" : "Scheduled";
    const homeSaved = state.favourites.has(match.home_id);
    const awaySaved = state.favourites.has(match.away_id);
    const saved = homeSaved || awaySaved;
    return `<article class="match-card">
      <div class="match-meta"><span class="match-meta-left"><span class="match-status ${status}">${statusLabel}</span><span>·</span><span>${escapeHtml(match.competition)}</span></span><span class="match-time">${escapeHtml(match.start_display)}</span></div>
      <div class="team-row">
        <div class="team-name"><span class="team-badge" aria-hidden="true">${initials(match.home_short)}</span><span>${escapeHtml(match.home_short)}</span></div>
        <div class="score ${hasScore ? "" : "pending"}">${escapeHtml(score)}</div>
        <div class="team-name away"><span>${escapeHtml(match.away_short)}</span><span class="team-badge" aria-hidden="true">${initials(match.away_short)}</span></div>
        <button class="favorite-button ${saved ? "saved" : ""}" data-fav-team="${escapeHtml(saved && homeSaved ? match.home_id : match.away_id)}" aria-label="${saved ? "Remove team from" : "Add team to"} favourites">${saved ? "★" : "☆"}</button>
      </div>
      ${match.group ? `<p class="match-foot">${escapeHtml(match.group)}</p>` : ""}
    </article>`;
  }

  function selectedMatches() {
    const q = $("#search-input").value.trim().toLocaleLowerCase();
    let matches;
    if (state.view === "live") matches = state.data.live;
    else if (state.view === "upcoming") matches = state.data.upcoming;
    else if (state.view === "results") matches = state.data.results;
    else if (state.view === "my-sports" && state.favourites.size) {
      matches = state.data.matches.filter((match) => state.favourites.has(match.home_id) || state.favourites.has(match.away_id));
      matches.sort((a, b) => {
        const order = { live: 0, scheduled: 1, finished: 2 };
        const statusDifference = order[a.status] - order[b.status];
        if (statusDifference) return statusDifference;
        if (a.status === "finished") return (b.start || "").localeCompare(a.start || "");
        return (a.start || "").localeCompare(b.start || "");
      });
    } else if (state.view === "my-sports") matches = state.data.upcoming;
    else matches = state.data.matches;
    if (q) matches = matches.filter((match) => `${match.home_team} ${match.away_team} ${match.competition}`.toLocaleLowerCase().includes(q));
    return matches;
  }

  function renderMatches() {
    const [title, description, matchesTitle, matchesSubtitle] = viewCopy[state.view];
    $("#view-title").textContent = title;
    $("#view-description").textContent = description;
    $("#matches-title").textContent = matchesTitle;
    $("#matches-subtitle").textContent = matchesSubtitle;
    $("#matches-panel").hidden = state.view === "standings";
    $("#table-panel").hidden = !["my-sports", "standings", "explore"].includes(state.view);
    $("#highlights-section").hidden = state.view === "standings";
    $("#explore-panel").hidden = state.view !== "explore";

    const matches = selectedMatches();
    const list = $("#matches-list");
    list.innerHTML = matches.slice(0, 12).map(fixtureCard).join("");
    const noMatches = matches.length === 0;
    $("#empty-state").hidden = !noMatches || state.view === "standings";
    if (noMatches) {
      $("#empty-title").textContent = state.view === "my-sports" && !state.favourites.size ? "Your touchline starts here" : "No matches to show";
      $("#empty-copy").textContent = state.view === "my-sports" && !state.favourites.size
        ? "Save a team with the star to build your personal matchday."
        : "No events match this view in the selected competition.";
    }

    const query = $("#search-input").value.trim().toLocaleLowerCase();
    const standings = state.data.standings.filter((row) => row.team.toLocaleLowerCase().includes(query));
    $("#standings-body").innerHTML = standings.length ? standings.map((row) => `
      <tr>
        <td>${row.rank}</td>
        <td class="club-cell"><span class="club"><span class="club-badge" aria-hidden="true">${initials(row.team)}</span><span>${escapeHtml(row.team)}</span></span></td>
        <td>${row.played}</td><td>${row.goal_difference > 0 ? "+" : ""}${row.goal_difference}</td><td class="points-cell">${row.points}</td>
        <td><button class="favorite-button ${state.favourites.has(row.team_id) ? "saved" : ""}" data-fav-team="${escapeHtml(row.team_id)}" aria-label="${state.favourites.has(row.team_id) ? "Unfollow" : "Follow"} ${escapeHtml(row.team)}">${state.favourites.has(row.team_id) ? "★" : "☆"}</button></td>
      </tr>`).join("") : `<tr><td class="table-empty" colspan="6">Standings are not available in the ESPN scoreboard feed.</td></tr>`;
    $("#table-footnote").textContent = state.data.standings.length
      ? "Select the star to follow a team."
      : "This feed provides match scoreboards, not league tables.";
    $("#table-subtitle").textContent = state.data.league.name;

    const teams = new Map();
    state.data.matches.forEach((match) => {
      teams.set(match.home_id, match.home_team);
      teams.set(match.away_id, match.away_team);
    });
    $("#explore-content").innerHTML = [...teams.entries()]
      .filter(([, team]) => !query || team.toLocaleLowerCase().includes(query))
      .map(([teamId, team]) => `<div class="explore-team"><span class="explore-team-badge" aria-hidden="true">${initials(team)}</span><span>${escapeHtml(team)}</span><button class="favorite-button ${state.favourites.has(teamId) ? "saved" : ""}" data-fav-team="${escapeHtml(teamId)}" aria-label="Toggle ${escapeHtml(team)} favourite">${state.favourites.has(teamId) ? "★" : "☆"}</button></div>`).join("");
    renderHighlights();
  }

  async function loadDashboard(force = false) {
    if (state.loading) {
      state.refreshQueued = true;
      return;
    }
    state.loading = true;
    $("#refresh-button").disabled = true;
    $("#refresh-main").disabled = true;
    $("#error-banner").hidden = true;
    setFreshness("Checking source…");
    const league = $("#league-select").value;
    try {
      const response = await fetch(`/api/dashboard?league=${encodeURIComponent(league)}&favourites=${encodeURIComponent(favQuery())}&refresh=${force ? "1" : "0"}`, { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || `Request failed (${response.status}).`);
      state.data = payload;
      $("#summary").textContent = payload.summary;
      $("#live-count").textContent = payload.live.length;
      $("#today-label").textContent = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short" }).format(new Date());
      const checked = new Date(payload.checked_at);
      setFreshness(`Checked ${checked.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`);
      $("#today-label").textContent = payload.upstream_updated_at
        ? `Source updated ${new Date(payload.upstream_updated_at).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`
        : "Source update time not provided";
      $("#today-label").title = "Latest update timestamp included in the returned fixture data";
      renderMatches();
    } catch (error) {
      $("#error-banner").textContent = `Football data is unavailable: ${error.message} Your view may be incomplete until the next successful refresh.`;
      $("#error-banner").hidden = false;
      setFreshness("Source unavailable", "error");
      $("#summary").textContent = "Could not prepare your football briefing because the data source did not respond.";
    } finally {
      state.loading = false;
      $("#refresh-button").disabled = false;
      $("#refresh-main").disabled = false;
      if (state.refreshQueued) {
        state.refreshQueued = false;
        loadDashboard();
      }
    }
  }

  function setRefreshInterval(seconds) {
    if (state.refreshTimer) clearInterval(state.refreshTimer);
    state.refreshTimer = seconds ? setInterval(loadDashboard, seconds * 1000) : null;
    localStorage.setItem("touchline-refresh-seconds", String(seconds));
  }

  document.querySelectorAll(".nav-item").forEach((button) => button.addEventListener("click", () => {
    document.querySelector(".nav-item.active")?.classList.remove("active");
    button.classList.add("active");
    state.view = button.dataset.view;
    renderMatches();
  }));
  $("#refresh-button").addEventListener("click", () => loadDashboard(true));
  $("#refresh-main").addEventListener("click", () => loadDashboard(true));
  $("#league-select").addEventListener("change", loadDashboard);
  $("#search-input").addEventListener("input", () => state.data && renderMatches());
  $("#standings-body").addEventListener("click", handleFavouriteClick);
  $("#matches-list").addEventListener("click", handleFavouriteClick);
  $("#explore-content").addEventListener("click", handleFavouriteClick);
  $("#refresh-select").addEventListener("change", (event) => setRefreshInterval(Number(event.target.value)));
  document.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      $("#search-input").focus();
    } else if (event.key === "Escape" && document.activeElement === $("#search-input")) {
      $("#search-input").value = "";
      $("#search-input").blur();
      if (state.data) renderMatches();
    }
  });

  function handleFavouriteClick(event) {
    const button = event.target.closest("[data-fav-team]");
    if (!button) return;
    const teamId = button.dataset.favTeam;
    if (state.favourites.has(teamId)) state.favourites.delete(teamId);
    else state.favourites.add(teamId);
    localStorage.setItem("touchline-favourites", JSON.stringify([...state.favourites]));
    if (state.data) renderMatches();
  }

  const refreshSelect = $("#refresh-select");
  const storedInterval = localStorage.getItem("touchline-refresh-seconds");
  const initialInterval = storedInterval === null ? Number(refreshSelect.dataset.default || 120) : Number(storedInterval);
  refreshSelect.value = String(initialInterval);
  setRefreshInterval(initialInterval);
  loadDashboard();
})();
