import React, { useEffect, useMemo, useState } from "react";
import NextOpponent from "./NextOpponent";
import { apiError } from "./api";

const POSITIONS = ["ALL", "GKP", "DEF", "MID", "FWD"];

export default function PlayersPage({
  eventId,
  leagueId,
  leagueEntries = [],
  selectedTeamId = null,
}) {
  const [players, setPlayers] = useState([]);
  const [ownership, setOwnership] = useState(null);
  const [position, setPosition] = useState("ALL");
  const [search, setSearch] = useState("");
  const [showAvailable, setShowAvailable] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [fixtures, setFixtures] = useState(null);
  const [fixtureRetry, setFixtureRetry] = useState(0);

  useEffect(() => {
    if (eventId == null) return;

    let cancelled = false;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const res = await fetch(`/predictions?event_id=${encodeURIComponent(eventId)}`);
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Request failed with status ${res.status}`);
        }
        const body = await res.json();
        if (!cancelled) setPlayers(body.data || []);
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setPlayers([]);
          setError(err.message || String(err));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [eventId, retry]);

  useEffect(() => {
    if (eventId == null) return;

    let cancelled = false;
    async function loadFixtures() {
      try {
        const res = await fetch(`/draft/player-fixtures?event_id=${encodeURIComponent(eventId)}`);
        if (!res.ok) throw await apiError(res);
        const body = await res.json();
        if (!body?.data || typeof body.data !== "object" || Array.isArray(body.data)) {
          throw new Error("Malformed fixture response.");
        }
        if (!cancelled) setFixtures({ eventId, data: body.data, error: "" });
      } catch (err) {
        console.error(err);
        if (!cancelled) setFixtures({ eventId, data: null, error: err.message || String(err) });
      }
    }

    setFixtures(null);
    loadFixtures();
    return () => {
      cancelled = true;
    };
  }, [eventId, fixtureRetry]);

  // Best-effort: ownership is supplementary, so failures leave the column empty.
  useEffect(() => {
    if (leagueId == null) return;

    let cancelled = false;
    async function loadOwners() {
      try {
        const res = await fetch(`/league/element_status?league_id=${encodeURIComponent(leagueId)}`);
        if (!res.ok) throw new Error(`Request failed with status ${res.status}`);
        const body = await res.json();
        if (!Array.isArray(body?.data)) throw new Error("Malformed ownership response.");
        const byElement = {};
        for (const s of body.data) {
          byElement[s.element] = s.owner;
        }
        if (!cancelled) setOwnership({ leagueId, owners: byElement, error: "" });
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setOwnership({ leagueId, owners: null, error: err.message || String(err) });
        }
      }
    }

    loadOwners();
    return () => {
      cancelled = true;
    };
  }, [leagueId]);

  const currentOwnership = ownership?.leagueId === leagueId ? ownership : null;
  const owners = currentOwnership?.owners;
  const currentFixtures = fixtures?.eventId === eventId ? fixtures : null;

  const ownerNames = useMemo(() => {
    const byEntryId = {};
    for (const entry of leagueEntries) {
      byEntryId[entry.entry_id] =
        entry.entry_name ||
        entry.player_first_name ||
        entry.team_name ||
        "";
    }
    return byEntryId;
  }, [leagueEntries]);

  const visible = useMemo(() => {
    const query = search.trim().toLowerCase();
    return players
      .filter((p) => position === "ALL" || p.position === position)
      .filter((p) => !query || String(p.web_name || "").toLowerCase().includes(query))
      .filter((p) => !showAvailable || (owners && owners[p.id] === null))
      .sort((a, b) => Number(b.pred_total_points || 0) - Number(a.pred_total_points || 0));
  }, [players, position, search, showAvailable, owners]);

  return (
    <section className="table players-page">
      <h2>Players — predicted points{eventId != null ? ` (GW ${eventId})` : ""}</h2>

      <div className="players-filters">
        <div className="players-position-filters" role="group" aria-label="Filter by position">
          {POSITIONS.map((pos) => (
            <button
              key={pos}
              type="button"
              onClick={() => setPosition(pos)}
              aria-pressed={position === pos}
            >
              {pos === "ALL" ? "All" : pos}
            </button>
          ))}
        </div>
        <input
          type="search"
          aria-label="Search player"
          placeholder="Search player..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <label className="players-availability-filter">
          <input
            type="checkbox"
            checked={showAvailable}
            disabled={!owners && !showAvailable}
            onChange={(e) => setShowAvailable(e.target.checked)}
          />
          Show available
        </label>
      </div>

      {currentOwnership?.error && (
        <p className="error">Ownership unavailable: {currentOwnership.error}</p>
      )}
      {currentFixtures?.error && (
        <>
          <p className="error">Fixtures unavailable: {currentFixtures.error}</p>
          <button type="button" onClick={() => setFixtureRetry((value) => value + 1)}>
            Retry fixtures
          </button>
        </>
      )}
      {eventId == null && <p>Waiting for the current gameweek...</p>}
      {loading && <p>Loading...</p>}
      {error && (
        <>
          <p className="error">{error}</p>
          <p>Temporary API failure. Retry in a moment.</p>
          <button type="button" onClick={() => setRetry((value) => value + 1)}>
            Retry predictions
          </button>
        </>
      )}

      {!loading && !error && eventId != null && (
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Name</th>
              <th>Position</th>
              <th>Predicted Points</th>
              <th>Next Opponent</th>
              <th>Owner</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((p, index) => (
              <tr key={p.id}>
                <td>{index + 1}</td>
                <td>{p.web_name}</td>
                <td>{p.position}</td>
                <td>{Number(p.pred_total_points || 0).toFixed(1)}</td>
                <td>
                  <NextOpponent
                    opponent={currentFixtures?.data?.[p.id]?.next_opponent}
                    difficulty={currentFixtures?.data?.[p.id]?.next_match_difficulty}
                  />
                </td>
                <td>
                  {ownerNames[owners?.[p.id]] || ""}
                  {selectedTeamId != null && owners?.[p.id] === selectedTeamId ? " (selected)" : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
