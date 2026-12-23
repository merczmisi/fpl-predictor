import React, { useState } from "react";

export default function PublicTeamResolver({ onResolved }) {
  const [entryId, setEntryId] = useState("");
  const [leagueId, setLeagueId] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function resolveTeam(requestedLeagueId = "") {
    const normalizedEntryId = entryId.trim();
    if (!/^\d+$/.test(normalizedEntryId) || Number(normalizedEntryId) <= 0) {
      setError("Enter a valid positive Draft team ID.");
      setResult(null);
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);
    try {
      const params = new URLSearchParams({ entry_id: normalizedEntryId });
      if (requestedLeagueId) params.set("league_id", requestedLeagueId);
      const response = await fetch(`/draft/resolve?${params}`);
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail || `Request failed with status ${response.status}`);
      }
      setResult(body);
      if (body.selected_league_id && onResolved) {
        onResolved({
          entryId: body.entry_id,
          leagueId: body.selected_league_id,
          entryName: body.entry_name,
        });
      }
    } catch (err) {
      setError(err.message || String(err));
    } finally {
      setLoading(false);
    }
  }

  function useLeague(requestedLeagueId) {
    resolveTeam(String(requestedLeagueId));
  }

  return (
    <section aria-label="Public Draft team resolver" className="team-resolver">
      <p>
        <strong>Draft team ID</strong>: enter your FPL Draft entry ID, not a Classic FPL team ID or league ID.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          resolveTeam("");
        }}
        style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}
      >
        <label>
          Draft team ID
          <input
            value={entryId}
            onChange={(event) => setEntryId(event.target.value)}
            inputMode="numeric"
          />
        </label>
        <button type="submit" disabled={loading}>
          {loading ? "Resolving..." : "Resolve team"}
        </button>
      </form>

      {result?.leagues?.length > 1 && (
        <div style={{ marginTop: 12 }}>
          <p>Select the Draft league for this team:</p>
          {result.leagues.map((league) => (
            <button
              key={league.league_id}
              type="button"
              onClick={() => useLeague(league.league_id)}
              disabled={loading}
            >
              {league.league_name} ({league.league_id})
            </button>
          ))}
        </div>
      )}

      {result?.selected_league_id && (
        <p>
          Selected: {result.leagues[0].league_name} (Draft league ID {result.selected_league_id})
        </p>
      )}

      <div style={{ marginTop: 12 }}>
        <label>
          Draft league ID
          <input
            value={leagueId}
            onChange={(event) => setLeagueId(event.target.value)}
            inputMode="numeric"
          />
        </label>
        <button
          type="button"
          onClick={() => {
            if (!/^\d+$/.test(leagueId.trim()) || Number(leagueId.trim()) <= 0) {
              setError("Enter a valid positive Draft league ID.");
              return;
            }
            useLeague(leagueId.trim());
          }}
          disabled={loading}
          style={{ marginLeft: 8 }}
        >
          Use league
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </section>
  );
}
