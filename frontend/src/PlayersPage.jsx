import React, { useEffect, useMemo, useState } from "react";

const POSITIONS = ["ALL", "GKP", "DEF", "MID", "FWD"];

export default function PlayersPage({
  eventId,
  leagueId,
  leagueEntries = [],
  selectedTeamId = null,
}) {
  const [players, setPlayers] = useState([]);
  const [owners, setOwners] = useState({});
  const [position, setPosition] = useState("ALL");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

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

  // Best-effort: ownership is supplementary, so failures leave the column empty.
  useEffect(() => {
    if (leagueId == null) return;

    let cancelled = false;
    async function loadOwners() {
      try {
        const res = await fetch(`/league/element_status?league_id=${encodeURIComponent(leagueId)}`);
        if (!res.ok) return;
        const body = await res.json();
        const byElement = {};
        for (const s of body.data || []) {
          byElement[s.element] = s.owner;
        }
        if (!cancelled) setOwners(byElement);
      } catch (err) {
        console.error(err);
      }
    }

    loadOwners();
    return () => {
      cancelled = true;
    };
  }, [leagueId]);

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
      .sort((a, b) => Number(b.pred_total_points || 0) - Number(a.pred_total_points || 0));
  }, [players, position, search]);

  return (
    <section className="table players-page">
      <h2>Players — predicted points{eventId != null ? ` (GW ${eventId})` : ""}</h2>

      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginBottom: 12 }}>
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
        <input
          type="search"
          placeholder="Search player..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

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
                  {ownerNames[owners[p.id]] || ""}
                  {owners[p.id] === selectedTeamId ? " (selected)" : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
