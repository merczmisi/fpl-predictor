import React, { useEffect, useMemo, useRef, useState } from "react";
import TeamPitch from "./TeamPitch";
import PlayersPage from "./PlayersPage";
import LeaguePage from "./LeaguePage";
import LandingPage from "./LandingPage";
import { apiError } from "./api";

// FDR 1 (easy) -> green, FDR 5 (difficult) -> red
const DIFFICULTY_COLORS = {
  1: "#2dc937",
  2: "#99c140",
  3: "#e7b416",
  4: "#db7b2b",
  5: "#cc3232",
};

function difficultyColor(difficulty) {
  return DIFFICULTY_COLORS[Number(difficulty)] || "transparent";
}

export default function App() {
  const [players, setPlayers] = useState([]);
  const [actualPicks, setActualPicks] = useState(null);
  const [lineupError, setLineupError] = useState("");
  const [publicSelection, setPublicSelection] = useState(null);
  const [viewedTeam, setViewedTeam] = useState(null);
  const publicRequestRef = useRef(0);
  const lineupRequestRef = useRef(0);
  const [error, setError] = useState("");
  const [gameError, setGameError] = useState("");
  const [loading, setLoading] = useState(false);
  const [eventId, setEventId] = useState(null);
  const [currentEventFinished, setCurrentEventFinished] = useState(null);
  const [currentEvent, setCurrentEvent] = useState(null);
  const [allLeagueEntries, setAllLeagueEntries] = useState([]);
  const [selectedTeamName, setSelectedTeamName] = useState("");
  const [tradedPlayers, setTradedPlayers] = useState({});
  const [tradeError, setTradeError] = useState("");
  const [tradeRetry, setTradeRetry] = useState(0);
  const [page, setPage] = useState("team");
  const [gameRetry, setGameRetry] = useState(0);
  const [publicSquadRetry, setPublicSquadRetry] = useState(0);
  const [lineupRetry, setLineupRetry] = useState(0);
  const [autoResolveTeam, setAutoResolveTeam] = useState(true);

  // Auto-load the game state (current/next event), so other
  // methods can rely on eventId/currentEvent already being populated.
  useEffect(() => {
    async function loadGameState() {
      try {
        const gameRes = await fetch("/game_state");
        if (!gameRes.ok) {
          throw await apiError(gameRes);
        }

        const gameBody = await gameRes.json();
        const resolvedEventId = gameBody.current_event_finished
          ? gameBody.next_event
          : gameBody.current_event;

        if (!Number.isInteger(resolvedEventId) || resolvedEventId <= 0) {
          throw new Error("The current Draft gameweek is unavailable.");
        }
        setCurrentEventFinished(gameBody.current_event_finished);
        setEventId(resolvedEventId);
        setCurrentEvent(gameBody.current_event);
      } catch (err) {
        console.error(err);
        setGameError(err.message || String(err));
      }
    }

    loadGameState();
  }, [gameRetry]);

  function selectTeam(entryId, entryName) {
    publicRequestRef.current += 1;
    setPlayers([]);
    setActualPicks(null);
    setLineupError("");
    setTradedPlayers({});
    setTradeError("");
    setSelectedTeamName(entryName || "");
    setError("");
    setLoading(eventId != null);
    setViewedTeam({ entryId });
  }

  function handlePublicResolved(selection) {
    setAllLeagueEntries(selection.leagueEntries);
    setPublicSelection(selection);
    selectTeam(selection.entryId, selection.entryName);
    setPage("team");
  }

  function handlePublicSelectionChanging() {
    publicRequestRef.current += 1;
    setPublicSelection(null);
    setViewedTeam(null);
    setAllLeagueEntries([]);
    setPlayers([]);
    setActualPicks(null);
    setLineupError("");
    setTradedPlayers({});
    setTradeError("");
    setSelectedTeamName("");
    setError("");
    setLoading(false);
  }

  useEffect(() => {
    if (!publicSelection || !viewedTeam || eventId == null) return;

    const requestId = ++publicRequestRef.current;
    setPlayers([]);
    setTradedPlayers({});
    setTradeError("");
    setLoading(true);
    setError("");

    async function loadPublicSquad() {
      try {
        const params = new URLSearchParams({
          entry_id: String(viewedTeam.entryId),
          league_id: String(publicSelection.leagueId),
          event_id: String(eventId),
        });
        const res = await fetch(`/draft/squad?${params}`);
        const body = await res.json();
        if (!res.ok) {
          throw await apiError(res);
        }
        if (publicRequestRef.current !== requestId) return;
        if (!Array.isArray(body.data)) {
          throw new Error("Malformed public squad response.");
        }
        setPlayers(body.data);
        loadPublicTrades();
      } catch (err) {
        if (publicRequestRef.current !== requestId) return;
        setPlayers([]);
        setError(err.message || String(err));
      } finally {
        if (publicRequestRef.current === requestId) setLoading(false);
      }
    }

    async function loadPublicTrades() {
      try {
        const params = new URLSearchParams({
          entry_id: String(viewedTeam.entryId),
          league_id: String(publicSelection.leagueId),
        });
        const res = await fetch(`/draft/trades?${params}`);
        const body = await res.json();
        if (!res.ok) {
          throw await apiError(res);
        }
        if (!Array.isArray(body.data)) {
          throw new Error("Malformed trade details response.");
        }
        if (publicRequestRef.current !== requestId) return;
        const byPlayerId = {};
        for (const trade of body.data) {
          byPlayerId[trade.player_id] = trade;
        }
        setTradedPlayers(byPlayerId);
      } catch (err) {
        if (publicRequestRef.current !== requestId) return;
        setTradeError(`Trade details unavailable: ${err.message || String(err)}`);
      }
    }

    loadPublicSquad();
    return () => {
      if (publicRequestRef.current === requestId) publicRequestRef.current += 1;
    };
  }, [publicSelection, viewedTeam, eventId, publicSquadRetry, tradeRetry]);

  useEffect(() => {
    const requestId = ++lineupRequestRef.current;
    setActualPicks(null);
    setLineupError("");
    if (
      !publicSelection ||
      !viewedTeam ||
      eventId == null ||
      currentEventFinished !== false
    ) {
      return () => {
        if (lineupRequestRef.current === requestId) lineupRequestRef.current += 1;
      };
    }

    async function loadActualLineup() {
      try {
        const params = new URLSearchParams({
          entry_id: String(viewedTeam.entryId),
          event_id: String(eventId),
        });
        const res = await fetch(`/draft/lineup?${params}`);
        const body = await res.json();
        if (!res.ok) {
          throw await apiError(res);
        }
        if (lineupRequestRef.current !== requestId) return;
        if (
          !Array.isArray(body.data) ||
          body.data.length === 0 ||
          body.data.some(
            (pick) =>
              !Number.isInteger(Number(pick.element)) ||
              !Number.isInteger(Number(pick.position)) ||
              Number(pick.position) < 1 ||
              Number(pick.position) > 15
          ) ||
          new Set(body.data.map((pick) => Number(pick.position))).size !== body.data.length
        ) {
          throw new Error("Malformed actual lineup response.");
        }
        setActualPicks(body.data);
      } catch (err) {
        if (lineupRequestRef.current !== requestId) return;
        setLineupError(err.message || String(err));
      }
    }

    loadActualLineup();
    return () => {
      if (lineupRequestRef.current === requestId) lineupRequestRef.current += 1;
    };
  }, [publicSelection, viewedTeam, eventId, currentEventFinished, lineupRetry]);

  // Formation view preserves the original API order: first 11 are the
  // starting XI, the remaining players are substitutes.
  const { starting, subs } = useMemo(() => {
    const normalized = players.map((p) => ({
      id: p.id,
      web_name: p.web_name || `${p.first_name || ""} ${p.second_name || ""}`.trim(),
      element_type: Number(p.element_type) || 0,
      team_code: p.team_code || null,
      event_started: p.event_started ?? null,
      event_points: Number(p.event_points || 0),
      next_opponent: p.next_opponent || null,
      expected_points: Number(p.expected_points || 0),
      suggested_starting: p.suggested_starting === true,
      suggested_sub_order: Number(p.suggested_sub_order || 0),
      // Keep the full raw record so the info dialog can show extra details.
      raw: p,
    }));
    if (currentEventFinished === false) {
      if (!actualPicks) return { starting: [], subs: [] };
      const playersById = new Map(normalized.map((player) => [player.id, player]));
      const byPosition = (min, max) =>
        actualPicks
          .filter((pick) => Number(pick.position) >= min && Number(pick.position) <= max)
          .sort((a, b) => Number(a.position) - Number(b.position))
          .map((pick) => playersById.get(Number(pick.element)))
          .filter(Boolean);
      return { starting: byPosition(1, 11), subs: byPosition(12, 15) };
    }

    const hasSuggestedLineup = normalized.some(
      (p) => p.suggested_starting || p.suggested_sub_order > 0
    );
    if (!hasSuggestedLineup) {
      return { starting: normalized.slice(0, 11), subs: normalized.slice(11, 15) };
    }
    const starting = normalized
      .filter((p) => p.suggested_starting)
      .sort((a, b) => {
        const positionDiff = a.element_type - b.element_type;
        return positionDiff || b.expected_points - a.expected_points || a.id - b.id;
      });
    const subs = normalized
      .filter((p) => p.suggested_sub_order > 0)
      .sort((a, b) => a.suggested_sub_order - b.suggested_sub_order);
    return { starting, subs };
  }, [players, actualPicks, currentEventFinished]);

  // Derive a sorted, selected columns view similar to the pandas snippet
  const selected = useMemo(() => {
    if (!players || players.length === 0) return [];

    const copy = [...players];
    copy.sort((a, b) => (Number(b.expected_points || 0) - Number(a.expected_points || 0)));

    return copy.map((p) => ({
      id: p.id,
      web_name: p.web_name || `${p.first_name || ""} ${p.second_name || ""}`.trim(),
      expected_points: Number(p.expected_points || 0),
      team: p.team || p.team_name || "",
      element_type: p.element_type || p.position || "",
      next_match_difficulty: p.next_match_difficulty ?? null,
      chance_of_playing_next_round: p.chance_of_playing_next_round ?? 100,
      next_opponent: p.next_opponent ?? null,
      event_points: Number(p.event_points || 0),
    }));
  }, [players]);

  const [pitchStarting, setPitchStarting] = useState(null);
  useEffect(() => {
    setPitchStarting(null);
  }, [starting]);
  const activeStarting = pitchStarting || starting;

  const totalXPFirst11 = useMemo(() => {
    return activeStarting.reduce((sum, p) => sum + (Number(p.expected_points) || 0), 0);
  }, [activeStarting]);

  const totalFirst11 = useMemo(() => {
    return activeStarting.reduce((sum, p) => sum + (Number(p.event_points) || 0), 0);
  }, [activeStarting]);

  const pointsDiff = totalFirst11 - totalXPFirst11;

  return (
    <div className="app">
      {publicSelection && (
        <header>
          <h1>FPL Draft — Expected Points</h1>
        </header>
      )}

      {publicSelection ? (
        <>
          <button type="button" onClick={() => {
            setAutoResolveTeam(false);
            setPage("team");
            handlePublicSelectionChanging();
          }}>
            Change team
          </button>
          <nav aria-label="Main menu" style={{ display: "flex", gap: 8, marginTop: 12, marginBottom: 12 }}>
            <button type="button" onClick={() => setPage("team")} aria-pressed={page === "team"}>
              Teams
            </button>
            <button type="button" onClick={() => setPage("players")} aria-pressed={page === "players"}>
              Players
            </button>
            <button type="button" onClick={() => setPage("league")} aria-pressed={page === "league"}>
              League
            </button>
          </nav>
        </>
      ) : (
        <LandingPage
          autoResolve={autoResolveTeam}
          onResolved={handlePublicResolved}
          onSelectionChanging={handlePublicSelectionChanging}
        />
      )}

      {publicSelection && page === "league" && (
        <LeaguePage leagueId={publicSelection.leagueId} />
      )}

      {publicSelection && page === "players" && (
        <PlayersPage
          eventId={eventId}
          leagueId={publicSelection?.leagueId ?? null}
          leagueEntries={publicSelection ? allLeagueEntries : []}
          selectedTeamId={viewedTeam?.entryId ?? null}
        />
      )}

      {page === "team" && <section aria-label="Team controls">
        {publicSelection && (
          <div className="team-controls" style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <button type="button" onClick={() => selectTeam(publicSelection.entryId, publicSelection.entryName)} aria-pressed={viewedTeam?.entryId === publicSelection.entryId}>
              My team
            </button>

            {allLeagueEntries
              .filter((entry) => entry.entry_id !== publicSelection.entryId)
              .map((entry) => (
              <button
                key={entry.entry_id}
                type="button"
                onClick={() => selectTeam(entry.entry_id, entry.entry_name)}
                aria-pressed={viewedTeam?.entryId === entry.entry_id}
              >
                {entry.entry_name}
              </button>
            ))}
          </div>
        )}
        {loading && <p>Loading squad...</p>}
        {publicSelection && eventId != null && currentEventFinished === false && !actualPicks && !lineupError && (
          <p>Loading actual lineup...</p>
        )}
        {lineupError && (
          <>
            <p className="error">Actual lineup unavailable: {lineupError}</p>
            <p>Temporary API failure. Retry in a moment.</p>
            <button type="button" onClick={() => setLineupRetry((value) => value + 1)}>
              Retry lineup
            </button>
          </>
        )}
        {publicSelection && eventId == null && !gameError && <p>Waiting for the current gameweek...</p>}
        {gameError && (
          <>
            <p className="error">{gameError}</p>
            <p>Temporary API failure. Retry in a moment.</p>
            <button type="button" onClick={() => setGameRetry((value) => value + 1)}>
              Retry gameweek
            </button>
          </>
        )}
        {error && (
          <>
            <p className="error">{error}</p>
            <p>Temporary API failure. Retry in a moment. If it continues, refresh the browser.</p>
            <button type="button" onClick={() => setPublicSquadRetry((value) => value + 1)}>
              Retry squad
            </button>
          </>
        )}
        {tradeError && (
          <>
            <p className="error">{tradeError}</p>
            <p>Temporary API failure. Retry in a moment.</p>
            <button type="button" onClick={() => setTradeRetry((value) => value + 1)}>
              Retry trade details
            </button>
          </>
        )}
      </section>}

      {page === "team" && players.length > 0 && (
        <>
          <div className="event-info">
            <h2>
              Gameweek: {eventId}
            </h2>
            {selectedTeamName &&  <h3 className="selected-team-name">{selectedTeamName}</h3>}
          </div>
          {currentEventFinished ? (
            <div className="points-summary">
                Expected points: {totalXPFirst11.toFixed(1)}{" "}
            </div>
          ) : (
            <div className="points-summary">
              Latest points
              <div className="total-points">
                {totalFirst11.toFixed(1)}
              </div>
              <div className="total-expected-points">
                xP: {totalXPFirst11.toFixed(1)}{" "}
                <span style={{ color: pointsDiff > 0 ? "green" : pointsDiff < 0 ? "red" : "inherit" }}>
                  ({pointsDiff > 0 ? "+" : ""}{pointsDiff.toFixed(1)})
                </span>
              </div>
            </div>
          )}

          <section className="pitch-section">
            {currentEventFinished === false && !actualPicks ? null : (
              <TeamPitch
                starting={starting}
                subs={subs}
                tradedPlayers={tradedPlayers}
                onStartingChange={setPitchStarting}
                isActualLineup={currentEventFinished === false}
              />
            )}
          </section>

          <section className="table">
            <h2>Players (sorted by expected_points)</h2>
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Expected Points</th>
                  <th>Next Opponent</th>
                </tr>
              </thead>
              <tbody>
                {selected.map((p) => (
                  <tr key={p.id}>
                    <td>{p.web_name}</td>
                    <td>{p.expected_points.toFixed(1)}</td>
                    <td>
                      <span
                        style={{
                          backgroundColor: difficultyColor(p.next_match_difficulty),
                          padding: "2px 6px",
                          borderRadius: "4px",
                        }}
                      >
                        {p.next_opponent}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  );
}
