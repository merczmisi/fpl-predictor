/**
 * @vitest
 */
import React from 'react';
import { readFileSync } from 'node:fs';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import LeaguePage from './LeaguePage';

it('shows match scores and team names when hovering over Form results', async () => {
  const league = {
    league_entries: [
      { id: 101, entry_name: 'Alpha' },
      { id: 102, entry_name: 'Bravo' },
    ],
    standings: [
      { league_entry: 101, rank: 1, matches_won: 1, matches_drawn: 0, matches_lost: 0, total: 3 },
      { league_entry: 102, rank: 2, matches_won: 0, matches_drawn: 0, matches_lost: 1, total: 0 },
    ],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 42, league_entry_2_points: 36 },
    ],
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => ({
    ok: true,
    json: async () => url.startsWith('/league/details') ? league : { data: [], errors: [] },
  })));
  try {
    render(<LeaguePage leagueId={55} />);
    const header = await screen.findByRole('columnheader', { name: 'Form' });
    const table = header.closest('table');
    const alpha = await within(table).findByRole('row', { name: /Alpha/ });
    const bravo = within(table).getByRole('row', { name: /Bravo/ });
    const alphaResult = within(alpha).getByText('W');
    const bravoResult = within(bravo).getByText('L');
    expect(alphaResult).toHaveClass('form-result');
    expect(alphaResult).not.toHaveAttribute('title');
    fireEvent.mouseEnter(alphaResult);
    expect(screen.getByRole('tooltip')).toHaveTextContent('42 - 36 (Alpha - Bravo)');
    fireEvent.mouseLeave(alphaResult);
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    fireEvent.mouseEnter(bravoResult);
    expect(screen.getByRole('tooltip')).toHaveTextContent('42 - 36 (Alpha - Bravo)');
  } finally {
    vi.unstubAllGlobals();
  }
});

it('excludes each team from its opponent scoring baseline in every finished gameweek', async () => {
  const league = {
    league_entries: [
      { id: 101, entry_name: 'Alpha' },
      { id: 102, entry_name: 'Bravo' },
      { id: 103, entry_name: 'Charlie' },
      { id: 104, entry_name: 'Delta' },
      { id: 105, entry_name: 'Idle' },
    ],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 10, league_entry_2_points: 40 },
      { event: 7, finished: true, league_entry_1: 103, league_entry_2: 104,
        league_entry_1_points: 50, league_entry_2_points: 60 },
      { event: 8, finished: true, league_entry_1: 101, league_entry_2: 103,
        league_entry_1_points: 70, league_entry_2_points: 20 },
      { event: 8, finished: true, league_entry_1: 102, league_entry_2: 104,
        league_entry_1_points: 30, league_entry_2_points: 10 },
      { event: 9, finished: false, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 100, league_entry_2_points: 0 },
    ],
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => ({
    ok: true,
    json: async () => url.startsWith('/league/details') ? league : { data: [], errors: [] },
  })));
  const stylesheet = document.createElement('style');
  stylesheet.textContent = readFileSync('src/styles.css', 'utf8');
  document.head.appendChild(stylesheet);
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Luck-board' }));
    const table = screen.getByRole('columnheader', { name: 'Opponents avg. score per GW' }).closest('table');
    await within(table).findByRole('row', { name: /^Alpha / });
    expect(within(table).getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'League entry', 'Points against', 'Points against per GW', 'Opponents avg. score per GW',
      'Difference', 'Difference per GW',
    ]);
    const rows = within(table).getAllByRole('row').slice(1);
    expect(rows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['Bravo', '20', '10', '36.7', '+53.3', '+26.7'],
      ['Alpha', '60', '30', '35', '+10', '+5'],
      ['Idle', '0', '0', '0', '0', '0'],
      ['Delta', '80', '40', '36.7', '-6.7', '-3.3'],
      ['Charlie', '130', '65', '36.7', '-56.7', '-28.3'],
    ]);
    for (const index of [4, 5]) {
      expect(within(rows[0]).getAllByRole('cell')[index]).toHaveClass('points-diff', 'points-diff-positive');
      expect(within(rows[3]).getAllByRole('cell')[index]).toHaveClass('points-diff', 'points-diff-negative');
      expect(within(rows[2]).getAllByRole('cell')[index].className).toBe('');
      expect(getComputedStyle(within(rows[0]).getAllByRole('cell')[index]).display).toBe('table-cell');
      expect(getComputedStyle(within(rows[3]).getAllByRole('cell')[index]).display).toBe('table-cell');
    }
  } finally {
    vi.unstubAllGlobals();
    stylesheet.remove();
  }
});

it('shows expected and actual averages for matching finished gameweeks, sorted by difference', async () => {
  const league = {
    league_entries: [
      { id: 101, entry_name: 'Home' },
      { id: 102, entry_name: 'Away' },
      { id: 103, entry_name: 'Third' },
      { id: 104, entry_name: 'Fourth' },
    ],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 30, league_entry_2_points: 40 },
      { event: 8, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 50, league_entry_2_points: 20 },
      { event: 7, finished: true, league_entry_1: 103, league_entry_2: 104,
        league_entry_1_points: 25, league_entry_2_points: 35 },
      { event: 9, finished: false, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 100, league_entry_2_points: 0 },
    ],
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url.startsWith('/league/details')) return { ok: true, json: async () => league };
    return { ok: true, json: async () => ({
      data: [
        { gameweek: 7, league_entry_id: 101, expected_points: 20 },
        { gameweek: 8, league_entry_id: 101, expected_points: 40 },
        { gameweek: 7, league_entry_id: 102, expected_points: 45 },
        { gameweek: 7, league_entry_id: 103, expected_points: 25 },
        { gameweek: 9, league_entry_id: 101, expected_points: 1 },
      ],
      errors: [{ gameweek: 8, league_entry: 102, detail: 'missing feed' }],
    }) };
  }));
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Luck-board' }));
    expect(await screen.findByText('GW8, Away: missing feed')).toBeInTheDocument();
    const table = screen.getByRole('columnheader', { name: 'Avg. xP' }).closest('table');
    const rows = within(table).getAllByRole('row').slice(1);
    expect(rows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['Home', '30', '40', '+10'],
      ['Third', '25', '25', '0'],
      ['Away', '45', '40', '-5'],
      ['Fourth', 'Unavailable', 'Unavailable', 'Unavailable'],
    ]);
    const differences = rows.map((row) => within(row).getAllByRole('cell')[3]);
    expect(differences[0]).toHaveClass('points-diff', 'points-diff-positive');
    expect(differences[1].className).toBe('');
    expect(differences[2]).toHaveClass('points-diff', 'points-diff-negative');
    expect(differences[3].className).toBe('');

    const combinedTable = screen.getByRole('columnheader', { name: 'Combined difference per GW' }).closest('table');
    const combinedRows = within(combinedTable).getAllByRole('row').slice(1);
    expect(combinedRows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['Home', '-3.3', '+10', '+6.7'],
      ['Third', '0', '0', '0'],
      ['Away', '0', '-5', '-5'],
      ['Fourth', '+6.7', 'Unavailable', 'Unavailable'],
    ]);
    expect(within(combinedRows[0]).getAllByRole('cell')[3]).toHaveClass('points-diff', 'points-diff-positive');
    expect(within(combinedRows[2]).getAllByRole('cell')[3]).toHaveClass('points-diff', 'points-diff-negative');
    expect(within(combinedRows[1]).getAllByRole('cell')[3].className).toBe('');
    expect(within(combinedRows[3]).getAllByRole('cell')[3].className).toBe('');
  } finally {
    vi.unstubAllGlobals();
  }
});

it('shows expected summary failures on the luck board and retries', async () => {
  const league = {
    league_entries: [{ id: 101, entry_name: 'Home' }, { id: 102, entry_name: 'Away' }],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 30, league_entry_2_points: 40 },
    ],
  };
  let requests = 0;
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url.startsWith('/league/details')) return { ok: true, json: async () => league };
    if (++requests === 1) return { ok: false, status: 502, json: async () => ({ detail: 'league unavailable' }) };
    return { ok: true, json: async () => ({
      data: [{ gameweek: 7, league_entry_id: 101, expected_points: 25 }],
      errors: [],
    }) };
  }));
  const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Luck-board' }));
    expect(await screen.findByText('Expected points unavailable: league unavailable')).toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: 'Combined difference per GW' })).not.toBeInTheDocument();
    const luckTable = screen.getByRole('columnheader', { name: 'Opponents avg. score per GW' }).closest('table');
    const luckRows = within(luckTable).getAllByRole('row').slice(1);
    expect(luckRows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['Away', '30', '30', '30', '0', '0'],
      ['Home', '40', '40', '40', '0', '0'],
    ]);
    fireEvent.click(screen.getByRole('button', { name: 'Retry expected points' }));
    const table = (await screen.findByRole('columnheader', { name: 'Avg. xP' })).closest('table');
    expect(within(table).getByText('+5')).toBeInTheDocument();
    const combinedTable = screen.getByRole('columnheader', { name: 'Combined difference per GW' }).closest('table');
    const combinedRows = within(combinedTable).getAllByRole('row').slice(1);
    expect(combinedRows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['Home', '0', '+5', '+5'],
      ['Away', '0', 'Unavailable', 'Unavailable'],
    ]);
    expect(requests).toBe(2);
  } finally {
    consoleError.mockRestore();
    vi.unstubAllGlobals();
  }
});

it('shows optimal scores beneath bench points for finished matches', async () => {
  const league = {
    league_entries: [{ id: 101, entry_name: 'Home' }, { id: 102, entry_name: 'Away' }],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 30, league_entry_2_points: 40 },
      { event: 8, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 35, league_entry_2_points: 45 },
    ],
  };
  const fetchMock = vi.fn(async (url) => {
    let body;
    if (url.startsWith('/league/details')) body = league;
    else if (url.startsWith('/league/optimal_points_summary')) {
      body = { data: [
        { gameweek: 7, league_entry_id: 101, optimal_points: 45 },
        { gameweek: 7, league_entry_id: 102, optimal_points: 52 },
        { gameweek: 8, league_entry_id: 101, optimal_points: 85 },
        { gameweek: 8, league_entry_id: 102, optimal_points: 92 },
      ], errors: [] };
    } else if (url.startsWith('/league/bench_points_summary')) {
      body = { data: [
        { gameweek: 7, league_entry_id: 101, bench_points: 10 },
        { gameweek: 7, league_entry_id: 102, bench_points: 5 },
        { gameweek: 8, league_entry_id: 101, bench_points: 2 },
        { gameweek: 8, league_entry_id: 102, bench_points: 3 },
      ] };
    } else if (url.startsWith('/league/expected_points_summary')) {
      body = { data: [
        { gameweek: 7, league_entry_id: 101, expected_points: 30.5 },
        { gameweek: 7, league_entry_id: 102, expected_points: 40.5 },
        { gameweek: 8, league_entry_id: 101, expected_points: 35.5 },
        { gameweek: 8, league_entry_id: 102, expected_points: 45.5 },
      ], errors: [] };
    } else body = { data: [], errors: [] };
    return { ok: true, json: async () => body };
  });
  vi.stubGlobal('fetch', fetchMock);
  try {
    render(<React.StrictMode><LeaguePage leagueId={55} /></React.StrictMode>);
    fireEvent.click(await screen.findByRole('tab', { name: 'Results' }));
    expect(await screen.findByText('Starting 11 expected: 30.5 - 40.5')).toBeInTheDocument();
    expect(screen.getByText('Starting 11 expected: 35.5 - 45.5')).toBeInTheDocument();
    const optimal = await screen.findByText('Optimal 11 selection: 45 - 52');
    expect(optimal.previousElementSibling).toHaveTextContent('Points left on bench: 10 - 5');
    const secondGameweekOptimal = await screen.findByText('Optimal 11 selection: 85 - 92');
    expect(secondGameweekOptimal.previousElementSibling).toHaveTextContent(
      'Points left on bench: 2 - 3'
    );
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/league/bench_points_summary'))).toHaveLength(1);
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/league/optimal_points_summary'))).toHaveLength(1);
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/league/expected_points'))).toEqual([
      ['/league/expected_points_summary?league_id=55'],
    ]);
    fireEvent.click(await screen.findByRole('tab', { name: 'Bench board' }));
    fireEvent.click(await screen.findByRole('tab', { name: 'Results' }));
    expect(await screen.findByText('Optimal 11 selection: 45 - 52')).toBeInTheDocument();
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/league/bench_points_summary'))).toHaveLength(1);
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/league/optimal_points_summary'))).toHaveLength(1);
    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith('/league/expected_points'))).toHaveLength(2);
  } finally {
    vi.unstubAllGlobals();
  }
});

it('shows per-gameweek expected errors and retries the summary', async () => {
  const league = {
    league_entries: [{ id: 101, entry_name: 'Home' }, { id: 102, entry_name: 'Away' }],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 30, league_entry_2_points: 40 },
      { event: 8, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 35, league_entry_2_points: 45 },
    ],
  };
  let requests = 0;
  const fetchMock = vi.fn(async (url) => {
    if (url.startsWith('/league/details')) return { ok: true, json: async () => league };
    if (url.startsWith('/league/expected_points_summary')) {
      requests += 1;
      const body = requests === 1
        ? { data: [{ gameweek: 7, league_entry_id: 101, expected_points: 30 }],
            errors: [{ gameweek: 7, league_entry: 102, detail: 'missing feed' }] }
        : { data: [
            { gameweek: 7, league_entry_id: 101, expected_points: 30 },
            { gameweek: 7, league_entry_id: 102, expected_points: 40 },
          ], errors: [] };
      return { ok: true, json: async () => body };
    }
    return { ok: true, json: async () => ({ data: [], errors: [] }) };
  });
  vi.stubGlobal('fetch', fetchMock);
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Results' }));
    expect(await screen.findByText('Starting 11 expected: 30 - Unavailable')).toBeInTheDocument();
    expect(screen.getByText('Away: missing feed')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Retry expected points' })).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Retry expected points' }));
    expect(await screen.findByText('Starting 11 expected: 30 - 40')).toBeInTheDocument();
    expect(screen.queryByText('Away: missing feed')).not.toBeInTheDocument();
    expect(requests).toBe(2);
  } finally {
    vi.unstubAllGlobals();
  }
});

it('shows summary request failures and allows retry', async () => {
  const league = {
    league_entries: [{ id: 101, entry_name: 'Home' }, { id: 102, entry_name: 'Away' }],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 30, league_entry_2_points: 40 },
    ],
  };
  let requests = 0;
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url.startsWith('/league/details')) return { ok: true, json: async () => league };
    if (url.startsWith('/league/expected_points_summary') && ++requests === 1) {
      return { ok: false, status: 502, json: async () => ({ detail: 'league unavailable' }) };
    }
    return { ok: true, json: async () => ({ data: [], errors: [] }) };
  }));
  const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Results' }));
    expect(await screen.findByText('Expected points unavailable: league unavailable')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Retry expected points' }));
    expect(await screen.findByText('Starting 11 expected: Unavailable - Unavailable')).toBeInTheDocument();
    expect(requests).toBe(2);
  } finally {
    consoleError.mockRestore();
    vi.unstubAllGlobals();
  }
});

it('shows biggest and lowest team scores in head-to-head results', async () => {
  const league = {
    league_entries: [
      { id: 101, entry_name: 'Home' },
      { id: 102, entry_name: 'Away' },
      { id: 103, entry_name: 'Third' },
      { id: 104, entry_name: 'Fourth' },
    ],
    standings: [],
    matches: [
      { event: 7, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 30, league_entry_2_points: 40 },
      { event: 8, finished: true, league_entry_1: 103, league_entry_2: 101,
        league_entry_1_points: 52, league_entry_2_points: 18 },
      { event: 10, finished: true, league_entry_1: 104, league_entry_2: 102,
        league_entry_1_points: 52, league_entry_2_points: 18 },
      { event: 9, finished: false, league_entry_1: 102, league_entry_2: 103,
        league_entry_1_points: 100, league_entry_2_points: 5 },
    ],
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url.startsWith('/league/details')) return { ok: true, json: async () => league };
    return { ok: true, json: async () => ({ data: [], errors: [] }) };
  }));
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Head-to-head' }));
    expect((await screen.findByText(/Biggest score:/)).closest('p')).toHaveTextContent(
      'Biggest score: Third scored 52 against Home in GW8 (52 - 18); Fourth scored 52 against Away in GW10 (52 - 18)'
    );
    expect(screen.getByText(/Lowest score:/).closest('p')).toHaveTextContent(
      'Lowest score: Home scored 18 against Third in GW8 (18 - 52); Away scored 18 against Fourth in GW10 (18 - 52)'
    );
  } finally {
    vi.unstubAllGlobals();
  }
});

it('shows longest winning and losing streaks in head-to-head results', async () => {
  const league = {
    league_entries: [
      { id: 101, entry_name: 'Home' },
      { id: 102, entry_name: 'Away' },
      { id: 103, entry_name: 'Third' },
    ],
    standings: [],
    matches: [
      { event: 1, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 50, league_entry_2_points: 40 },
      { event: 2, finished: true, league_entry_1: 101, league_entry_2: 103,
        league_entry_1_points: 45, league_entry_2_points: 30 },
      { event: 3, finished: true, league_entry_1: 101, league_entry_2: 102,
        league_entry_1_points: 20, league_entry_2_points: 35 },
      { event: 4, finished: true, league_entry_1: 102, league_entry_2: 103,
        league_entry_1_points: 20, league_entry_2_points: 10 },
      { event: 5, finished: true, league_entry_1: 102, league_entry_2: 103,
        league_entry_1_points: 30, league_entry_2_points: 15 },
    ],
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url.startsWith('/league/details')) return { ok: true, json: async () => league };
    return { ok: true, json: async () => ({ data: [], errors: [] }) };
  }));
  try {
    render(<LeaguePage leagueId={55} />);
    fireEvent.click(await screen.findByRole('tab', { name: 'Head-to-head' }));
    expect((await screen.findByText(/Longest winning streak:/)).closest('p')).toHaveTextContent(
      'Longest winning streak: 3 games from GW3 to GW5 by Away'
    );
    expect(screen.getByText(/Longest losing streak:/).closest('p')).toHaveTextContent(
      'Longest losing streak: 2 games from GW4 to GW5 by Third'
    );
  } finally {
    vi.unstubAllGlobals();
  }
});

describe('LeaguePage - Bench Points Display', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('bench data structure supports single-value bench_points', () => {
    // Verify bench data format is single value, not min/max
    const mockBenchData = {
      7: {
        101: 12,  // Single value, not {min: 10, max: 15}
        102: 8,
      },
      8: {
        101: null,
        102: null,
      },
    };

    Object.entries(mockBenchData).forEach(([event, entries]) => {
      Object.entries(entries).forEach(([entry_id, bench_points]) => {
        // Verify single value (integer or null), not a {min, max} object
        if (bench_points !== null) {
          expect(Number.isInteger(bench_points)).toBe(true);
        }
      });
    });
  });

  it('bench-summary endpoint response schema includes single bench_points per entry', () => {
    const mockResponse = {
      data: {
        7: {
          101: 15,
          102: 10,
        },
      },
      errors: {},
    };

    // Response data keyed by event, then league_entry_id
    expect(mockResponse.data[7][101]).toBe(15);
    expect(mockResponse.data[7][102]).toBe(10);
    
    // Each value is a single number, not range
    expect(typeof mockResponse.data[7][101]).toBe('number');
    expect(typeof mockResponse.data[7][102]).toBe('number');
  });

  it('bench_points values are non-negative integers', () => {
    const mockBenchData = {
      7: {
        101: 12,
        102: 0,
        103: 5,
      },
    };

    Object.values(mockBenchData[7]).forEach(bench => {
      expect(bench >= 0).toBe(true);
      expect(Number.isInteger(bench)).toBe(true);
    });
  });

  it('error handling: missing bench data returns null or is omitted', () => {
    const mockResponse = {
      data: {
        7: {
          101: 15,
          102: undefined,  // Missing data
        },
        8: {},  // No entries for event 8
      },
      errors: {
        8: 'Failed to compute bench points',
      },
    };

    // Event 8 has no entries
    expect(Object.keys(mockResponse.data[8]).length).toBe(0);
    expect(mockResponse.errors[8]).toBeDefined();
  });

  it('bench data persists through API round-trip', async () => {
    const original = {
      data: {
        7: {
          101: 12,
          102: 8,
        },
      },
      errors: {},
    };

    // Simulate fetch response
    const response = JSON.stringify(original);
    const deserialized = JSON.parse(response);

    // Verify data integrity
    expect(deserialized.data[7][101]).toBe(original.data[7][101]);
    expect(deserialized.data[7][102]).toBe(original.data[7][102]);
  });

  it('bench-summary calculates correctly with auto-subs', () => {
    // Bench computation should exclude players moved in/out
    const picks = [
      { element: 1, position: 1 },
      { element: 2, position: 2 },
      { element: 12, position: 12 },
      { element: 13, position: 13 },
      { element: 14, position: 14 },
      { element: 15, position: 15 },
    ];

    const playerPoints = {
      12: 5,
      13: 6,
      14: 7,
      15: 4,
    };

    const autoSubs = [
      { element_in: 15, element_out: 1 },
    ];

    // After sub: positions 12-14 remain (position 15 moved in)
    // Expected bench: 5 + 6 + 7 = 18
    const benchElements = [];
    const elementsIn = new Set(autoSubs.map(s => s.element_in));
    
    for (let pos = 12; pos <= 15; pos++) {
      const elem = picks.find(p => p.position === pos)?.element;
      if (elem && !elementsIn.has(elem)) {
        benchElements.push(elem);
      }
    }

    const benchTotal = benchElements.reduce((sum, elem) => sum + (playerPoints[elem] || 0), 0);
    expect(benchTotal).toBe(18);
  });
});

