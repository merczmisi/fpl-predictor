import React, { useEffect, useMemo, useRef, useState } from "react";

function buildMatchups(payload) {
  const entries = payload?.league_entries || [];
  const matches = payload?.matches || [];
  const names = {};
  for (const e of entries) names[e.id] = e.entry_name || e.entry_name || String(e.id);

  const sorted = [...entries].sort((a, b) => a.id - b.id);
  const rows = new Map();
  for (let i = 0; i < sorted.length; i++) {
    for (let j = i + 1; j < sorted.length; j++) {
      rows.set(`${sorted[i].id}-${sorted[j].id}`, {
        key: `${sorted[i].id}-${sorted[j].id}`,
        a: sorted[i].id,
        b: sorted[j].id,
        aName: names[sorted[i].id],
        bName: names[sorted[j].id],
        aWins: 0,
        draws: 0,
        bWins: 0,
        aPoints: 0,
        bPoints: 0,
      });
    }
  }

  for (const m of matches) {
    if (!m.finished) continue;
    const p1 = Number(m.league_entry_1_points) || 0;
    const p2 = Number(m.league_entry_2_points) || 0;
    const [lo, hi] = m.league_entry_1 < m.league_entry_2 ? [1, 2] : [2, 1];
    const row = rows.get(
      `${Math.min(m.league_entry_1, m.league_entry_2)}-${Math.max(m.league_entry_1, m.league_entry_2)}`
    );
    if (!row) continue;
    const loPts = lo === 1 ? p1 : p2;
    const hiPts = hi === 1 ? p1 : p2;
    row.aPoints += loPts;
    row.bPoints += hiPts;
    if (loPts > hiPts) row.aWins += 1;
    else if (loPts < hiPts) row.bWins += 1;
    else row.draws += 1;
  }
  return [...rows.values()];
}

// Largest point margin among finished matches; optionally only those where `teamId` is the `role` ("winner" or "loser").
function findBiggestResult(payload, teamId, role) {
  const names = {};
  for (const e of payload?.league_entries || []) names[e.id] = e.entry_name || String(e.id);

  let best = null;
  for (const m of payload?.matches || []) {
    if (!m.finished) continue;
    const p1 = Number(m.league_entry_1_points) || 0;
    const p2 = Number(m.league_entry_2_points) || 0;
    if (p1 === p2) continue;
    const winner = p1 > p2 ? m.league_entry_1 : m.league_entry_2;
    const loser = p1 > p2 ? m.league_entry_2 : m.league_entry_1;
    if (teamId != null && (role === "winner" ? winner : loser) !== teamId) continue;
    const margin = Math.abs(p1 - p2);
    if (!best || margin > best.margin) {
      best = {
        margin,
        event: m.event,
        winner: names[winner],
        loser: names[loser],
        winnerPoints: Math.max(p1, p2),
        loserPoints: Math.min(p1, p2),
      };
    }
  }
  return best;
}

// Highest or lowest individual team score in a finished match.
function findExtremeScore(payload, teamId, extreme) {
  const names = {};
  for (const e of payload?.league_entries || []) names[e.id] = e.entry_name || String(e.id);

  let extremePoints = null;
  let results = [];
  for (const m of payload?.matches || []) {
    if (!m.finished) continue;

    const sides = [
      {
        teamId: m.league_entry_1,
        points: Number(m.league_entry_1_points) || 0,
        opponentId: m.league_entry_2,
        opponentPoints: Number(m.league_entry_2_points) || 0,
      },
      {
        teamId: m.league_entry_2,
        points: Number(m.league_entry_2_points) || 0,
        opponentId: m.league_entry_1,
        opponentPoints: Number(m.league_entry_1_points) || 0,
      },
    ];

    for (const side of sides) {
      if (teamId != null && side.teamId !== teamId) continue;
      const isNewExtreme =
        extremePoints === null ||
        (extreme === "highest" && side.points > extremePoints) ||
        (extreme === "lowest" && side.points < extremePoints);

      if (isNewExtreme) {
        extremePoints = side.points;
        results = [{
          event: m.event,
          team: names[side.teamId] || String(side.teamId),
          opponent: names[side.opponentId] || String(side.opponentId),
          teamPoints: side.points,
          opponentPoints: side.opponentPoints,
        }];
      } else if (side.points === extremePoints) {
        results.push({
          event: m.event,
          team: names[side.teamId] || String(side.teamId),
          opponent: names[side.opponentId] || String(side.opponentId),
          teamPoints: side.points,
          opponentPoints: side.opponentPoints,
        });
      }
    }
  }
  return results;
}

// Longest run of wins or losses in consecutive finished match gameweeks.
function findLongestStreak(payload, teamId, type) {
  const names = {};
  for (const e of payload?.league_entries || []) names[e.id] = e.entry_name || String(e.id);

  const histories = new Map();
  for (const m of payload?.matches || []) {
    if (!m.finished) continue;
    const p1 = Number(m.league_entry_1_points) || 0;
    const p2 = Number(m.league_entry_2_points) || 0;
    const event = Number(m.event);

    const sides = [
      { teamId: m.league_entry_1, result: p1 > p2 ? "win" : p1 < p2 ? "loss" : "draw" },
      { teamId: m.league_entry_2, result: p2 > p1 ? "win" : p2 < p1 ? "loss" : "draw" },
    ];
    for (const side of sides) {
      if (teamId != null && side.teamId !== teamId) continue;
      if (!histories.has(side.teamId)) histories.set(side.teamId, []);
      histories.get(side.teamId).push({ event, result: side.result });
    }
  }

  let longestLength = 0;
  let longest = [];
  for (const [team, history] of histories) {
    history.sort((a, b) => a.event - b.event);
    let current = null;
    for (const match of history) {
      const wantedResult = type === "win" ? "win" : "loss";
      const consecutive =
        current &&
        match.event === current.endEvent + 1;

      if (match.result === wantedResult && (consecutive || !current)) {
        if (!consecutive) {
          current = { startEvent: match.event, endEvent: match.event, length: 1 };
        } else {
          current.endEvent = match.event;
          current.length += 1;
        }
      } else if (match.result === wantedResult) {
        current = { startEvent: match.event, endEvent: match.event, length: 1 };
      } else {
        current = null;
      }

      if (current && current.length > longestLength) {
        longestLength = current.length;
        longest = [{ team: names[team] || String(team), ...current }];
      } else if (current && current.length === longestLength) {
        longest.push({ team: names[team] || String(team), ...current });
      }
    }
  }
  return longest;
}

const FORM_COLORS = { W: "#2e9e4f", L: "#d64545", D: "#f0952b" };

function buildStandings(payload) {
  const names = {};
  for (const e of payload?.league_entries || []) names[e.id] = e.entry_name || String(e.id);

  const results = {};
  const finished = (payload?.matches || [])
    .filter((m) => m.finished)
    .sort((a, b) => (a.event || 0) - (b.event || 0));
  for (const m of finished) {
    const p1 = Number(m.league_entry_1_points) || 0;
    const p2 = Number(m.league_entry_2_points) || 0;
    const r1 = p1 > p2 ? "W" : p1 < p2 ? "L" : "D";
    const r2 = r1 === "W" ? "L" : r1 === "L" ? "W" : "D";
    const matchTitle = `${p1} - ${p2} (${names[m.league_entry_1] || String(m.league_entry_1)} - ${names[m.league_entry_2] || String(m.league_entry_2)})`;
    (results[m.league_entry_1] ||= []).push({ result: r1, matchTitle });
    (results[m.league_entry_2] ||= []).push({ result: r2, matchTitle });
  }

  return [...(payload?.standings || [])]
    .sort((a, b) => (a.rank_sort ?? a.rank) - (b.rank_sort ?? b.rank))
    .map((s) => ({
      id: s.league_entry,
      rank: s.rank,
      name: names[s.league_entry] || String(s.league_entry),
      won: s.matches_won,
      drawn: s.matches_drawn,
      lost: s.matches_lost,
      total: s.total,
      form: (results[s.league_entry] || []).slice(-5),
    }));
}

function buildGameweekResults(payload) {
    const names = {};
    for (const entry of payload?.league_entries || []) {
      names[entry.id] = entry.entry_name || String(entry.id);
    }

    const gameweeks = new Map();
    for (const match of payload?.matches || []) {
      if (!match.finished) continue;
      const results = gameweeks.get(match.event) || [];
      results.push({
        key: `${match.event}-${match.league_entry_1}-${match.league_entry_2}`,
        entry1: names[match.league_entry_1] || String(match.league_entry_1),
        entry2: names[match.league_entry_2] || String(match.league_entry_2),
        id1: match.league_entry_1,
        id2: match.league_entry_2,
        points1: Number(match.league_entry_1_points) || 0,
        points2: Number(match.league_entry_2_points) || 0,
      });
      gameweeks.set(match.event, results);
    }

    return [...gameweeks.entries()]
      .sort(([eventA], [eventB]) => eventB - eventA)
      .map(([event, results]) => ({ event, results }));
}

function buildLuckBoard(payload) {
  const entries = payload?.league_entries || [];
  const stats = new Map(
    entries.map((entry) => [
      entry.id,
      {
        id: entry.id,
        name: entry.entry_name || String(entry.id),
        pointsAgainst: 0,
        averageTotal: 0,
        difference: 0,
        gameweeks: 0,
      },
    ])
  );
  const gameweeks = new Map();

  for (const match of payload?.matches || []) {
    if (!match.finished) continue;
    const points1 = Number(match.league_entry_1_points) || 0;
    const points2 = Number(match.league_entry_2_points) || 0;
    const performances = gameweeks.get(match.event) || [];
    performances.push(
      { entry: match.league_entry_1, points: points1 },
      { entry: match.league_entry_2, points: points2 }
    );
    gameweeks.set(match.event, performances);
  }

  for (const performances of gameweeks.values()) {
    const totalPoints = performances.reduce((sum, performance) => sum + performance.points, 0);
    for (let i = 0; i < performances.length; i += 2) {
      const entry1 = stats.get(performances[i].entry);
      const entry2 = stats.get(performances[i + 1].entry);
      if (!entry1 || !entry2) continue;

      const average1 = (totalPoints - performances[i].points) / (performances.length - 1);
      const average2 = (totalPoints - performances[i + 1].points) / (performances.length - 1);
      entry1.pointsAgainst += performances[i + 1].points;
      entry1.averageTotal += average1;
      entry1.difference += average1 - performances[i + 1].points;
      entry1.gameweeks += 1;

      entry2.pointsAgainst += performances[i].points;
      entry2.averageTotal += average2;
      entry2.difference += average2 - performances[i].points;
      entry2.gameweeks += 1;
    }
  }

  return [...stats.values()]
    .map((entry) => ({
      ...entry,
      pointsAgainstPerGameweek: entry.gameweeks ? entry.pointsAgainst / entry.gameweeks : 0,
      averagePerGameweek: entry.gameweeks ? entry.averageTotal / entry.gameweeks : 0,
      differencePerGameweek: entry.gameweeks ? entry.difference / entry.gameweeks : 0,
    }))
    .sort((a, b) => b.difference - a.difference || a.pointsAgainst - b.pointsAgainst);
}

function formatPoints(points) {
  return Number.isInteger(points) ? String(points) : points.toFixed(1);
}

function differenceClassName(difference) {
  if (difference > 0) return "points-diff points-diff-positive";
  if (difference < 0) return "points-diff points-diff-negative";
  return undefined;
}

function formatDifference(difference) {
  return difference === null ? "Unavailable" : `${difference > 0 ? "+" : ""}${formatPoints(difference)}`;
}

function buildExpectedLuckBoard(payload, summary) {
  const predictions = new Map(
    (summary?.data || []).map((record) => [
      `${record.gameweek}-${record.league_entry_id}`,
      record.expected_points,
    ])
  );
  const stats = new Map(
    (payload?.league_entries || []).map((entry) => [
      entry.id,
      { id: entry.id, name: entry.entry_name || String(entry.id), expected: 0, actual: 0, count: 0 },
    ])
  );

  for (const match of payload?.matches || []) {
    if (!match.finished) continue;
    for (const [id, actual] of [
      [match.league_entry_1, match.league_entry_1_points],
      [match.league_entry_2, match.league_entry_2_points],
    ]) {
      const stat = stats.get(id);
      const expected = predictions.get(`${match.event}-${id}`);
      if (!stat || !Number.isFinite(expected) || !Number.isFinite(actual)) continue;
      stat.expected += expected;
      stat.actual += actual;
      stat.count += 1;
    }
  }

  return [...stats.values()]
    .map((entry) => ({
      ...entry,
      averageExpected: entry.count ? entry.expected / entry.count : null,
      averageActual: entry.count ? entry.actual / entry.count : null,
      difference: entry.count ? (entry.actual - entry.expected) / entry.count : null,
    }))
    .sort((a, b) => {
      if (a.difference === null) return b.difference === null ? 0 : 1;
      if (b.difference === null) return -1;
      return b.difference - a.difference;
    });
}

function buildBenchBoard(benchData, entries) {
  if (!benchData || !benchData.data) return [];
  
  const entryNames = new Map(entries.map((e) => [e.id, e.entry_name || String(e.id)]));
  const stats = new Map(
    entries.map((entry) => [
      entry.id,
      {
        id: entry.id,
        name: entry.entry_name || String(entry.id),
        total: 0,
        points: [],
      },
    ])
  );

  for (const record of benchData.data) {
    const stat = stats.get(record.league_entry_id);
    if (stat) {
      stat.total += record.bench_points;
      stat.points.push(record.bench_points);
    }
  }

  return [...stats.values()]
    .map((entry) => ({
      id: entry.id,
      name: entry.name,
      total: entry.total,
      average: entry.points.length > 0 ? entry.total / entry.points.length : 0,
      max: entry.points.length > 0 ? Math.max(...entry.points) : 0,
    }))
    .sort((a, b) => b.total - a.total);
}

function GameweekResults({
  event,
  results,
  expectedSummary,
  expectedSummaryError,
  onRetryExpectedSummary,
  benchSummary,
  benchSummaryError,
  onRetryBenchSummary,
  optimalSummary,
  optimalSummaryError,
  onRetryOptimalSummary,
}) {
  const points = new Map(
    (expectedSummary?.data || [])
      .filter((item) => item.gameweek === event)
      .map((item) => [item.league_entry_id, item.expected_points])
  );
  const displayPoints = (id) => points.has(id) ? formatPoints(points.get(id)) : "Unavailable";
  const expectedErrors = (expectedSummary?.errors || []).filter((item) => item.gameweek === event);
  
  const bench = new Map(
    (benchSummary?.data || [])
      .filter((item) => item.gameweek === event)
      .map((item) => [item.league_entry_id, item.bench_points])
  );
  const displayBench = (id) => bench.has(id) ? formatPoints(bench.get(id)) : "Unavailable";
  const optimal = new Map(
    (optimalSummary?.data || [])
      .filter((item) => item.gameweek === event)
      .map((item) => [item.league_entry_id, item.optimal_points])
  );
  const displayOptimal = (id) => optimal.has(id) ? formatPoints(optimal.get(id)) : "Unavailable";
  const optimalErrors = (optimalSummary?.errors || []).filter((item) => item.gameweek === event);

  return (
    <section className="gameweek-results">
      <h3>Gameweek {event}</h3>
      <ul>
        {results.map((result) => {
          return (
            <li className="gameweek-result" key={result.key}>
              <span className="gameweek-result-entry">{result.entry1}</span>
              <strong>{result.points1} - {result.points2}</strong>
              <span className="gameweek-result-entry gameweek-result-away">{result.entry2}</span>
              <span className="gameweek-result-expected">
                Starting 11 expected: {expectedSummary ? `${displayPoints(result.id1)} - ${displayPoints(result.id2)}` : expectedSummaryError ? "Unavailable" : "Loading..."}
              </span>
              <span className="gameweek-result-bench">
                Points left on bench: {benchSummary ? `${displayBench(result.id1)} - ${displayBench(result.id2)}` : benchSummaryError ? "Unavailable" : "Loading..."}
              </span>
              <span className="gameweek-result-bench">
                Optimal 11 selection: {optimalSummary ? `${displayOptimal(result.id1)} - ${displayOptimal(result.id2)}` : optimalSummaryError ? "Unavailable" : "Loading..."}
              </span>
            </li>
          );
        })}
      </ul>
      {(expectedSummaryError || expectedErrors.length > 0) && (
        <div className="error" role="alert">
          {expectedSummaryError && <p>Expected points unavailable: {expectedSummaryError}</p>}
          {expectedErrors.map((item) => {
            const result = results.find((row) => row.id1 === item.league_entry || row.id2 === item.league_entry);
            const name = result && (result.id1 === item.league_entry ? result.entry1 : result.entry2);
            return <p key={item.league_entry}>{name || item.league_entry}: {item.detail}</p>;
          })}
          <p>Temporary API failure. Retry in a moment.</p>
          <button type="button" onClick={onRetryExpectedSummary}>Retry expected points</button>
        </div>
      )}
      {benchSummaryError && (
        <div className="error" role="alert">
          <p>Bench points unavailable: {benchSummaryError}</p>
          <p>Temporary API failure. Retry in a moment.</p>
          <button type="button" onClick={onRetryBenchSummary}>Retry bench points</button>
        </div>
      )}
      {(optimalSummaryError || optimalErrors.length > 0) && (
        <div className="error" role="alert">
          {optimalSummaryError && <p>Optimal points unavailable: {optimalSummaryError}</p>}
          {optimalErrors.map((item) => {
            const result = results.find((row) => row.id1 === item.league_entry || row.id2 === item.league_entry);
            const name = result && (result.id1 === item.league_entry ? result.entry1 : result.entry2);
            return <p key={`${item.gameweek}-${item.league_entry}`}>{name || item.league_entry}: {item.detail}</p>;
          })}
          <p>Temporary API failure. Retry in a moment.</p>
          <button type="button" onClick={onRetryOptimalSummary}>Retry optimal points</button>
        </div>
      )}
    </section>
  );
}

export default function LeaguePage({ leagueId }) {
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activeView, setActiveView] = useState("standings");
  const [sortBy, setSortBy] = useState("rank");
  const [sortAsc, setSortAsc] = useState(true);
  const [formTooltip, setFormTooltip] = useState(null);
  const [benchData, setBenchData] = useState(null);
  const [benchLoading, setBenchLoading] = useState(false);
  const [benchError, setBenchError] = useState("");
  const [leagueDetailsRetry, setLeagueDetailsRetry] = useState(0);
  const [expectedSummary, setExpectedSummary] = useState({ leagueId: null, data: null, error: "" });
  const [expectedSummaryRetry, setExpectedSummaryRetry] = useState(0);
  const [benchSummary, setBenchSummary] = useState({ leagueId: null, data: null, error: "" });
  const [optimalSummary, setOptimalSummary] = useState({ leagueId: null, data: null, error: "" });
  const [benchSummaryRetry, setBenchSummaryRetry] = useState(0);
  const [optimalSummaryRetry, setOptimalSummaryRetry] = useState(0);
  const benchSummaryCache = useRef(new Map());
  const optimalSummaryCache = useRef(new Map());

  useEffect(() => {
    if (leagueId == null) return;
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const res = await fetch(`/league/details?league_id=${encodeURIComponent(leagueId)}`);
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Request failed with status ${res.status}`);
        }
        const body = await res.json();
        if (!cancelled) setPayload(body);
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setPayload(null);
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
  }, [leagueId, leagueDetailsRetry]);

  useEffect(() => {
    if (leagueId == null || activeView !== "bench-board") return;
    const cacheKey = String(leagueId);
    if (benchSummaryCache.current.has(cacheKey)) {
      setBenchData(benchSummaryCache.current.get(cacheKey));
      setBenchError("");
      setBenchLoading(false);
      return;
    }
    let cancelled = false;
    async function load() {
      setBenchLoading(true);
      setBenchError("");
      try {
        const res = await fetch(`/league/bench_points_summary?league_id=${encodeURIComponent(leagueId)}`);
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Request failed with status ${res.status}`);
        }
        const body = await res.json();
        if (!cancelled) {
          benchSummaryCache.current.set(cacheKey, body);
          setBenchData(body);
        }
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setBenchData(null);
          setBenchError(err.message || String(err));
        }
      } finally {
        if (!cancelled) setBenchLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [leagueId, activeView, benchSummaryRetry]);

  useEffect(() => {
    if (leagueId == null || (activeView !== "results" && activeView !== "luck-board")) return;
    let cancelled = false;
    async function load() {
      setExpectedSummary({ leagueId, data: null, error: "" });
      try {
        const res = await fetch(
          `/league/expected_points_summary?league_id=${encodeURIComponent(leagueId)}`
        );
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Request failed with status ${res.status}`);
        }
        const body = await res.json();
        if (!cancelled) {
          setExpectedSummary({ leagueId, data: body, error: "" });
        }
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setExpectedSummary({ leagueId, data: null, error: err.message || String(err) });
        }
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [leagueId, activeView, expectedSummaryRetry]);

  useEffect(() => {
    if (leagueId == null || activeView !== "results") return;
    const cacheKey = String(leagueId);
    if (benchSummaryCache.current.has(cacheKey)) {
      setBenchSummary({ leagueId, data: benchSummaryCache.current.get(cacheKey), error: "" });
      return;
    }
    let cancelled = false;
    async function load() {
      setBenchSummary({ leagueId, data: null, error: "" });
      try {
        const res = await fetch(
          `/league/bench_points_summary?league_id=${encodeURIComponent(leagueId)}`
        );
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Request failed with status ${res.status}`);
        }
        const body = await res.json();
        if (!cancelled) {
          benchSummaryCache.current.set(cacheKey, body);
          setBenchSummary({ leagueId, data: body, error: "" });
        }
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setBenchSummary({ leagueId, data: null, error: err.message || String(err) });
        }
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [leagueId, activeView, benchSummaryRetry]);

  useEffect(() => {
    if (leagueId == null || activeView !== "results") return;
    const cacheKey = String(leagueId);
    if (optimalSummaryCache.current.has(cacheKey)) {
      setOptimalSummary({ leagueId, data: optimalSummaryCache.current.get(cacheKey), error: "" });
      return;
    }
    let cancelled = false;
    async function load() {
      setOptimalSummary({ leagueId, data: null, error: "" });
      try {
        const res = await fetch(
          `/league/optimal_points_summary?league_id=${encodeURIComponent(leagueId)}`
        );
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Request failed with status ${res.status}`);
        }
        const body = await res.json();
        if (!cancelled) {
          optimalSummaryCache.current.set(cacheKey, body);
          setOptimalSummary({ leagueId, data: body, error: "" });
        }
      } catch (err) {
        console.error(err);
        if (!cancelled) {
          setOptimalSummary({ leagueId, data: null, error: err.message || String(err) });
        }
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [leagueId, activeView, optimalSummaryRetry]);

  const [selected, setSelected] = useState("ALL");
  const entries = useMemo(
    () => [...(payload?.league_entries || [])].sort((a, b) => (a.entry_name || "").localeCompare(b.entry_name || "")),
    [payload]
  );

  // When filtering, orient each row so the selected team is always first.
  const matchups = useMemo(() => {
    const all = buildMatchups(payload);
    if (selected === "ALL") return all;
    const id = Number(selected);
    return all
      .filter((m) => m.a === id || m.b === id)
      .map((m) =>
        m.a === id
          ? m
          : {
              ...m,
              a: m.b,
              b: m.a,
              aName: m.bName,
              bName: m.aName,
              aWins: m.bWins,
              bWins: m.aWins,
              aPoints: m.bPoints,
              bPoints: m.aPoints,
            }
      );
  }, [payload, selected]);

  const biggestDefeat = useMemo(
    () => findBiggestResult(payload, selected === "ALL" ? null : Number(selected), "loser"),
    [payload, selected]
  );
  const biggestWin = useMemo(
    () => (selected === "ALL" ? null : findBiggestResult(payload, Number(selected), "winner")),
    [payload, selected]
  );
  const biggestScore = useMemo(
    () => findExtremeScore(payload, selected === "ALL" ? null : Number(selected), "highest"),
    [payload, selected]
  );
  const lowestScore = useMemo(
    () => findExtremeScore(payload, selected === "ALL" ? null : Number(selected), "lowest"),
    [payload, selected]
  );
  const longestWinningStreak = useMemo(
    () => findLongestStreak(payload, selected === "ALL" ? null : Number(selected), "win"),
    [payload, selected]
  );
  const longestLosingStreak = useMemo(
    () => findLongestStreak(payload, selected === "ALL" ? null : Number(selected), "loss"),
    [payload, selected]
  );

  const standings = useMemo(() => buildStandings(payload), [payload]);
  const gameweekResults = useMemo(() => buildGameweekResults(payload), [payload]);
  const luckBoard = useMemo(() => buildLuckBoard(payload), [payload]);
  const expectedLuckBoard = useMemo(
    () => buildExpectedLuckBoard(payload, expectedSummary.leagueId === leagueId ? expectedSummary.data : null),
    [payload, expectedSummary, leagueId]
  );
  const combinedLuckBoard = useMemo(() => {
    const expectedById = new Map(expectedLuckBoard.map((entry) => [entry.id, entry.difference]));
    return luckBoard.map((entry) => {
      const expectedDifference = expectedById.get(entry.id) ?? null;
      return {
        id: entry.id,
        name: entry.name,
        opponentDifference: entry.differencePerGameweek,
        expectedDifference,
        combinedDifference: expectedDifference === null ? null : entry.differencePerGameweek + expectedDifference,
      };
    }).sort((a, b) => {
      if (a.combinedDifference === null) return b.combinedDifference === null ? 0 : 1;
      if (b.combinedDifference === null) return -1;
      return b.combinedDifference - a.combinedDifference;
    });
  }, [luckBoard, expectedLuckBoard]);
  const benchBoard = useMemo(() => buildBenchBoard(benchData, payload?.league_entries || []), [benchData, payload]);

  const sortedStandings = useMemo(() => {
    const sorted = [...standings];
    sorted.sort((a, b) => {
      let aVal, bVal;
      if (sortBy === "form") {
        aVal = a.form.reduce((sum, match) => sum + (match.result === "W" ? 3 : match.result === "D" ? 1 : 0), 0);
        bVal = b.form.reduce((sum, match) => sum + (match.result === "W" ? 3 : match.result === "D" ? 1 : 0), 0);
      } else {
        aVal = a[sortBy];
        bVal = b[sortBy];
      }
      return sortAsc ? aVal - bVal : bVal - aVal;
    });
    return sorted;
  }, [standings, sortBy, sortAsc]);

  const handleColumnClick = (column) => {
    if (sortBy === column) {
      setSortAsc(!sortAsc);
    } else {
      setSortBy(column);
      setSortAsc(column === "rank");
    }
  };

  const showFormTooltip = (event, id, text) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    setFormTooltip({
      id,
      text,
      left: bounds.left + bounds.width / 2,
      top: bounds.bottom + 6,
    });
  };

  return (
    <section className="table" aria-label="League">
      <h2>League</h2>
      <div className="league-tabs" role="tablist" aria-label="League views">
        <button
          id="league-standings-tab"
          type="button"
          role="tab"
          aria-selected={activeView === "standings"}
          aria-controls="league-standings-panel"
          onClick={() => setActiveView("standings")}
        >
          Standings
        </button>
        <button
          id="league-head-to-head-tab"
          type="button"
          role="tab"
          aria-selected={activeView === "head-to-head"}
          aria-controls="league-head-to-head-panel"
          onClick={() => setActiveView("head-to-head")}
        >
          Head-to-head
        </button>
        <button
          id="league-results-tab"
          type="button"
          role="tab"
          aria-selected={activeView === "results"}
          aria-controls="league-results-panel"
          onClick={() => setActiveView("results")}
        >
          Results
        </button>
        <button
          id="league-luck-board-tab"
          type="button"
          role="tab"
          aria-selected={activeView === "luck-board"}
          aria-controls="league-luck-board-panel"
          onClick={() => setActiveView("luck-board")}
        >
          Luck-board
        </button>
        <button
          id="league-bench-board-tab"
          type="button"
          role="tab"
          aria-selected={activeView === "bench-board"}
          aria-controls="league-bench-board-panel"
          onClick={() => setActiveView("bench-board")}
        >
          Bench board
        </button>
      </div>
      {loading && <p>Loading...</p>}
      {error && (
        <>
          <p className="error">{error}</p>
          <p>Temporary API failure. Retry in a moment.</p>
          <button type="button" onClick={() => setLeagueDetailsRetry((value) => value + 1)}>
            Retry league details
          </button>
        </>
      )}
      <div
        id="league-standings-panel"
        role="tabpanel"
        aria-labelledby="league-standings-tab"
        tabIndex={0}
        hidden={activeView !== "standings"}
      >
        {!loading && !error && (
          <table>
            <thead>
              <tr>
                <th onClick={() => handleColumnClick("rank")} style={{ cursor: "pointer" }}>#</th>
                <th onClick={() => handleColumnClick("name")} style={{ cursor: "pointer" }}>Team</th>
                <th onClick={() => handleColumnClick("won")} style={{ cursor: "pointer" }}>W</th>
                <th onClick={() => handleColumnClick("drawn")} style={{ cursor: "pointer" }}>D</th>
                <th onClick={() => handleColumnClick("lost")} style={{ cursor: "pointer" }}>L</th>
                <th onClick={() => handleColumnClick("total")} style={{ cursor: "pointer" }}>Pts</th>
                <th onClick={() => handleColumnClick("form")} style={{ cursor: "pointer" }}>Form</th>
              </tr>
            </thead>
            <tbody>
              {sortedStandings.map((s) => (
                <tr key={s.id}>
                  <td>{s.rank}</td>
                  <td>{s.name}</td>
                  <td>{s.won}</td>
                  <td>{s.drawn}</td>
                  <td>{s.lost}</td>
                  <td>{s.total}</td>
                  <td>
                    {s.form.map(({ result, matchTitle }, i) => {
                      const tooltipId = `${s.id}-${i}`;
                      return (
                        <span
                          key={i}
                          className="form-result"
                          tabIndex={0}
                          onMouseEnter={(event) => showFormTooltip(event, tooltipId, matchTitle)}
                          onMouseLeave={() => setFormTooltip(null)}
                          onFocus={(event) => showFormTooltip(event, tooltipId, matchTitle)}
                          onBlur={() => setFormTooltip(null)}
                          style={{
                            display: "inline-block",
                            width: 22,
                            marginRight: 2,
                            textAlign: "center",
                            color: "#fff",
                            borderRadius: 3,
                            background: FORM_COLORS[result],
                          }}
                        >
                          {result}
                          {formTooltip?.id === tooltipId && (
                            <span
                              className="form-tooltip"
                              id="league-form-tooltip"
                              role="tooltip"
                              style={{ left: formTooltip.left, top: formTooltip.top }}
                            >
                              {formTooltip.text}
                            </span>
                          )}
                        </span>
                      );
                    })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <div
        id="league-head-to-head-panel"
        role="tabpanel"
        aria-labelledby="league-head-to-head-tab"
        tabIndex={0}
        hidden={activeView !== "head-to-head"}
      >
        {!loading && !error && (
          <>
            <label style={{ display: "inline-block", marginBottom: 12 }}>
              Team:{" "}
              <select value={selected} onChange={(e) => setSelected(e.target.value)}>
                <option value="ALL">All teams</option>
                {entries.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.entry_name}
                  </option>
                ))}
              </select>
            </label>
            <table>
              <thead>
                <tr>
                  <th>Matchup</th>
                  <th>W</th>
                  <th>D</th>
                  <th>L</th>
                  <th>Points</th>
                </tr>
              </thead>
              <tbody>
                {matchups.map((m) => (
                  <tr key={m.key}>
                    <td>
                      {m.aName} - {m.bName}
                    </td>
                    <td>{m.aWins}</td>
                    <td>{m.draws}</td>
                    <td>{m.bWins}</td>
                    <td>
                      {m.aPoints} - {m.bPoints}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {selected !== "ALL" && (
              <p>
                <strong>Biggest win (selected team):</strong>{" "}
                {biggestWin
                  ? `${biggestWin.winner} beat ${biggestWin.loser} ${biggestWin.winnerPoints}-${biggestWin.loserPoints} in GW${biggestWin.event} (margin ${biggestWin.margin})`
                  : "No wins yet"}
              </p>
            )}
            <p>
              <strong>Biggest defeat{selected === "ALL" ? "" : " (selected team)"}:</strong>{" "}
              {biggestDefeat
                ? `${biggestDefeat.loser} lost ${biggestDefeat.loserPoints}-${biggestDefeat.winnerPoints} to ${biggestDefeat.winner} in GW${biggestDefeat.event} (margin ${biggestDefeat.margin})`
                : "No defeats yet"}
            </p>
            <p>
              <strong>Biggest score{selected === "ALL" ? "" : " (selected team)"}:</strong>{" "}
              {biggestScore.length > 0
                ? biggestScore
                    .map((result) => `${result.team} scored ${result.teamPoints} against ${result.opponent} in GW${result.event} (${result.teamPoints} - ${result.opponentPoints})`)
                    .join("; ")
                : "No scores yet"}
            </p>
            <p>
              <strong>Lowest score{selected === "ALL" ? "" : " (selected team)"}:</strong>{" "}
              {lowestScore.length > 0
                ? lowestScore
                    .map((result) => `${result.team} scored ${result.teamPoints} against ${result.opponent} in GW${result.event} (${result.teamPoints} - ${result.opponentPoints})`)
                    .join("; ")
                : "No scores yet"}
            </p>
            <p>
              <strong>Longest winning streak{selected === "ALL" ? "" : " (selected team)"}:</strong>{" "}
              {longestWinningStreak.length > 0
                ? longestWinningStreak
                    .map((result) => `${result.length} games from GW${result.startEvent} to GW${result.endEvent} by ${result.team}`)
                    .join("; ")
                : "No wins yet"}
            </p>
            <p>
              <strong>Longest losing streak{selected === "ALL" ? "" : " (selected team)"}:</strong>{" "}
              {longestLosingStreak.length > 0
                ? longestLosingStreak
                    .map((result) => `${result.length} games from GW${result.startEvent} to GW${result.endEvent} by ${result.team}`)
                    .join("; ")
                : "No losses yet"}
            </p>
          </>
        )}
      </div>
      <div
        id="league-results-panel"
        role="tabpanel"
        aria-labelledby="league-results-tab"
        tabIndex={0}
        hidden={activeView !== "results"}
      >
        {!loading && !error && (
          gameweekResults.length > 0 ? (
            gameweekResults.map(({ event, results }) => (
              activeView === "results" && (
                <GameweekResults
                  key={event}
                  event={event}
                  results={results}
                  expectedSummary={expectedSummary.leagueId === leagueId ? expectedSummary.data : null}
                  expectedSummaryError={expectedSummary.leagueId === leagueId ? expectedSummary.error : ""}
                  onRetryExpectedSummary={() => setExpectedSummaryRetry((value) => value + 1)}
                  benchSummary={benchSummary.leagueId === leagueId ? benchSummary.data : null}
                  benchSummaryError={benchSummary.leagueId === leagueId ? benchSummary.error : ""}
                  onRetryBenchSummary={() => {
                    benchSummaryCache.current.delete(String(leagueId));
                    setBenchSummaryRetry((value) => value + 1);
                  }}
                  optimalSummary={optimalSummary.leagueId === leagueId ? optimalSummary.data : null}
                  optimalSummaryError={optimalSummary.leagueId === leagueId ? optimalSummary.error : ""}
                  onRetryOptimalSummary={() => {
                    optimalSummaryCache.current.delete(String(leagueId));
                    setOptimalSummaryRetry((value) => value + 1);
                  }}
                />
              )
            ))
          ) : (
            <p>No completed gameweek results yet.</p>
          )
        )}
      </div>
      <div
        id="league-luck-board-panel"
        role="tabpanel"
        aria-labelledby="league-luck-board-tab"
        tabIndex={0}
        hidden={activeView !== "luck-board"}
      >
        {!loading && !error && (
          <>
          <h3>Opponent scoring luck</h3>
            <p>
              Positive difference means a team&apos;s opponents scored below the average of the other teams.
            </p>
            <table>
              <thead>
                <tr>
                  <th>League entry</th>
                  <th>Points against</th>
                  <th>Points against per GW</th>
                  <th>Opponents avg. score per GW</th>
                  <th>Difference</th>
                  <th>Difference per GW</th>
                </tr>
              </thead>
              <tbody>
                {luckBoard.map((entry) => (
                  <tr key={entry.id}>
                    <td>{entry.name}</td>
                    <td>{entry.pointsAgainst}</td>
                    <td>{formatPoints(entry.pointsAgainstPerGameweek)}</td>
                    <td>{formatPoints(entry.averagePerGameweek)}</td>
                    <td className={differenceClassName(entry.difference)}>
                      {entry.difference > 0 ? "+" : ""}
                      {formatPoints(entry.difference)}
                    </td>
                    <td className={differenceClassName(entry.differencePerGameweek)}>
                      {entry.differencePerGameweek > 0 ? "+" : ""}
                      {formatPoints(entry.differencePerGameweek)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {activeView === "luck-board" && (
              <>
                <h3>Expected vs actual points</h3>
                <p>Avg. diff. is actual minus expected, using finished gameweeks with both values.</p>
                {expectedSummary.leagueId !== leagueId || (!expectedSummary.data && !expectedSummary.error) ? (
                  <p>Loading expected points...</p>
                ) : expectedSummary.error ? (
                  <div className="error" role="alert">
                    <p>Expected points unavailable: {expectedSummary.error}</p>
                    <button type="button" onClick={() => setExpectedSummaryRetry((value) => value + 1)}>
                      Retry expected points
                    </button>
                  </div>
                ) : (
                  <>
                    {expectedSummary.data.errors?.length > 0 && (
                      <div className="error" role="alert">
                        <p>Some expected points are unavailable; averages exclude those gameweeks.</p>
                        {expectedSummary.data.errors.map((item) => {
                          const entry = payload?.league_entries?.find((row) => row.id === item.league_entry);
                          return <p key={`${item.gameweek}-${item.league_entry}`}>
                            GW{item.gameweek}, {entry?.entry_name || item.league_entry}: {item.detail}
                          </p>;
                        })}
                        <button type="button" onClick={() => setExpectedSummaryRetry((value) => value + 1)}>
                          Retry expected points
                        </button>
                      </div>
                    )}
                    <table>
                      <thead>
                        <tr>
                          <th>League entry</th>
                          <th>Avg. xP</th>
                          <th>Avg. actual</th>
                          <th>Avg. diff.</th>
                        </tr>
                      </thead>
                      <tbody>
                        {expectedLuckBoard.map((entry) => (
                          <tr key={entry.id}>
                            <td>{entry.name}</td>
                            <td>{entry.averageExpected === null ? "Unavailable" : formatPoints(entry.averageExpected)}</td>
                            <td>{entry.averageActual === null ? "Unavailable" : formatPoints(entry.averageActual)}</td>
                            <td className={differenceClassName(entry.difference)}>
                              {entry.difference === null ? "Unavailable" : `${entry.difference > 0 ? "+" : ""}${formatPoints(entry.difference)}`}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <h3>Combined luck</h3>
                    <p>
                      Combined difference adds the two per-gameweek averages.
                    </p>
                    <table>
                      <thead>
                        <tr>
                          <th>League entry</th>
                          <th>Opponent difference per GW</th>
                          <th>Expected vs actual avg. diff.</th>
                          <th>Combined difference per GW</th>
                        </tr>
                      </thead>
                      <tbody>
                        {combinedLuckBoard.map((entry) => (
                          <tr key={entry.id}>
                            <td>{entry.name}</td>
                            <td className={differenceClassName(entry.opponentDifference)}>
                              {formatDifference(entry.opponentDifference)}
                            </td>
                            <td className={differenceClassName(entry.expectedDifference)}>
                              {formatDifference(entry.expectedDifference)}
                            </td>
                            <td className={differenceClassName(entry.combinedDifference)}>
                              {formatDifference(entry.combinedDifference)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </>
                )}
              </>
            )}
          </>
        )}
      </div>
      <div
        id="league-bench-board-panel"
        role="tabpanel"
        aria-labelledby="league-bench-board-tab"
        tabIndex={0}
        hidden={activeView !== "bench-board"}
      >
        {benchLoading && <p>Loading...</p>}
        {benchError && (
          <>
            <p className="error">{benchError}</p>
            <p>Temporary API failure. Retry in a moment.</p>
            <button type="button" onClick={() => setBenchSummaryRetry((value) => value + 1)}>
              Retry bench board
            </button>
          </>
        )}
        {!benchLoading && !benchError && (
          <table>
            <thead>
              <tr>
                <th>Team</th>
                <th>Total</th>
                <th>Average</th>
                <th>Max</th>
              </tr>
            </thead>
            <tbody>
              {benchBoard.map((entry) => (
                <tr key={entry.id}>
                  <td>{entry.name}</td>
                  <td>{formatPoints(entry.total)}</td>
                  <td>{formatPoints(entry.average)}</td>
                  <td>{formatPoints(entry.max)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
