import React, { useEffect, useRef, useState } from "react";
import { apiError } from "./api";

const TEAM_STORAGE_KEY = "fpl-draft.team-id";
const LEAGUE_STORAGE_KEY = "fpl-draft.league-id";

function readStoredSelection() {
  try {
    return {
      entryId: window.localStorage.getItem(TEAM_STORAGE_KEY) || "",
      leagueId: window.localStorage.getItem(LEAGUE_STORAGE_KEY) || "",
    };
  } catch {
    return { entryId: "", leagueId: "" };
  }
}

export default function PublicTeamResolver({ autoResolve = true, onResolved, onSelectionChanging }) {
  const [initialSelection] = useState(readStoredSelection);
  const [entryId, setEntryId] = useState(initialSelection.entryId);
  const [leagueId, setLeagueId] = useState(initialSelection.leagueId);
  const [result, setResult] = useState(null);
  const [showLeagueInput, setShowLeagueInput] = useState(false);
  const [error, setError] = useState("");
  const [upstreamError, setUpstreamError] = useState(false);
  const [loading, setLoading] = useState(false);
  const requestRef = useRef(0);

  function invalidateSelection() {
    requestRef.current += 1;
    setResult(null);
    setLoading(false);
    onSelectionChanging?.();
  }

  useEffect(() => {
    if (autoResolve && /^\d+$/.test(initialSelection.entryId) && Number(initialSelection.entryId) > 0) {
      resolveTeam(initialSelection.leagueId, initialSelection.entryId);
    }
  }, []);

  async function resolveTeam(requestedLeagueId = "", requestedEntryId = null) {
    if (!requestedLeagueId) setShowLeagueInput(false);
    const normalizedEntryId = (requestedEntryId ?? entryId).trim();
    if (!/^\d+$/.test(normalizedEntryId) || Number(normalizedEntryId) <= 0) {
      setError("Enter a valid positive Draft team ID.");
      setUpstreamError(false);
      setResult(null);
      invalidateSelection();
      return;
    }

    invalidateSelection();
    const requestId = requestRef.current;
    setLoading(true);
    setError("");
    setUpstreamError(false);
    setResult(null);
    try {
      const params = new URLSearchParams({ entry_id: normalizedEntryId });
      if (requestedLeagueId) params.set("league_id", requestedLeagueId);
      const response = await fetch(`/draft/resolve?${params}`);
      if (!response.ok) {
        throw await apiError(response);
      }
      const body = await response.json();
      if (requestRef.current !== requestId) return;
      if (body.selected_league_id && !Array.isArray(body.league_entries)) {
        throw new Error("Malformed Draft league entries in resolution response.");
      }
      const selectedLeague = Array.isArray(body.leagues)
        ? body.leagues.find((league) => String(league.league_id) === String(body.selected_league_id))
        : null;
      if (body.selected_league_id && (typeof selectedLeague?.league_name !== "string" || !selectedLeague.league_name.trim())) {
        throw new Error("Malformed Draft league name in resolution response.");
      }
      try {
        window.localStorage.setItem(TEAM_STORAGE_KEY, String(body.entry_id));
        if (body.selected_league_id) {
          window.localStorage.setItem(LEAGUE_STORAGE_KEY, String(body.selected_league_id));
          setLeagueId(String(body.selected_league_id));
        } else {
          window.localStorage.removeItem(LEAGUE_STORAGE_KEY);
          setLeagueId("");
        }
      } catch {
        // Browser storage may be unavailable; resolution can continue in memory.
      }
      setResult(body);
      setShowLeagueInput(body.leagues?.length > 1);
      if (body.selected_league_id && onResolved) {
        onResolved({
          entryId: body.entry_id,
          leagueId: body.selected_league_id,
          leagueName: selectedLeague.league_name,
          entryName: body.entry_name,
          leagueEntries: body.league_entries,
        });
      }
    } catch (err) {
      if (requestRef.current === requestId) {
        setError(err.message || String(err));
        setUpstreamError(true);
      }
    } finally {
      if (requestRef.current === requestId) setLoading(false);
    }
  }

  function useLeague(requestedLeagueId) {
    resolveTeam(String(requestedLeagueId));
  }

  return (
    <section aria-label="Public Draft team resolver" className="team-resolver">
      <p>
        Enter your FPL Draft entry ID!
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          resolveTeam("");
        }}
        className="team-resolver-form"
      >
        <label>
          <input
            aria-label="Draft team ID"
            placeholder="e.g. 299995"
            value={entryId}
            onChange={(event) => {
              setEntryId(event.target.value);
              setShowLeagueInput(false);
              invalidateSelection();
            }}
            inputMode="numeric"
          />
        </label>
        <button type="submit" disabled={loading}>
          {loading ? "Resolving..." : "REVEAL MY TEAM"}
        </button>
      </form>

      <details className="team-id-help">
        <summary>Where&apos;s my ID?</summary>
        <ol>
          <li>
            Open <a href="https://draft.premierleague.com">draft.premierleague.com</a> and sign in. Tap <strong>Points</strong>.
          </li>
          <li>
            Tap the address bar, copy the following number:
            <p className="team-id-example">
              <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
                <path d="M17 8h-1V6a4 4 0 0 0-8 0v2H7a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-9a2 2 0 0 0-2-2ZM10 6a2 2 0 1 1 4 0v2h-4v-2Z" />
              </svg>
              <span>draft.premierleague.com/entry/<mark>299995</mark>/event/11</span>
            </p>
          </li>
        </ol>
      </details>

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
          Selected: {result.leagues.find((league) => String(league.league_id) === String(result.selected_league_id)).league_name} (Draft league ID {result.selected_league_id})
        </p>
      )}

      {showLeagueInput && (
        <div style={{ marginTop: 12 }}>
          <label>
            Draft league ID
            <input
              placeholder="Draft league ID"
              value={leagueId}
              onChange={(event) => {
                setLeagueId(event.target.value);
                invalidateSelection();
              }}
              inputMode="numeric"
            />
          </label>
          <button
            type="button"
            onClick={() => {
              if (!/^\d+$/.test(leagueId.trim()) || Number(leagueId.trim()) <= 0) {
                setError("Enter a valid positive Draft league ID.");
                setUpstreamError(false);
                invalidateSelection();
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
      )}
      {error && (
        <>
          <p className="error">{error}</p>
          {upstreamError && (
            <>
              <p>Temporary API failure. Retry in a moment. If it continues, refresh the browser.</p>
              <button type="button" onClick={() => resolveTeam("", entryId)}>
                Retry team lookup
              </button>
            </>
          )}
        </>
      )}
    </section>
  );
}
