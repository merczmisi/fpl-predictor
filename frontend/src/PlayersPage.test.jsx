import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import PlayersPage from "./PlayersPage";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("filters explicitly unowned players alongside position and search filters", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url) => ({
    ok: true,
    json: async () => url.startsWith("/predictions")
      ? { data: [
          { id: 1, web_name: "Available Mid", position: "MID", pred_total_points: 5 },
          { id: 2, web_name: "Owned Mid", position: "MID", pred_total_points: 8 },
          { id: 3, web_name: "Available Def", position: "DEF", pred_total_points: 7 },
          { id: 4, web_name: "Unknown Mid", position: "MID", pred_total_points: 6 },
        ] }
      : url.startsWith("/draft/player-fixtures")
      ? { data: {} }
      : { data: [
          { element: 1, owner: null },
          { element: 2, owner: 42 },
          { element: 3, owner: null },
        ] },
  })));

  render(<PlayersPage eventId={1} leagueId={55} leagueEntries={[{ entry_id: 42, entry_name: "Team" }]} />);
  expect(await screen.findByText("Owned Mid")).toBeInTheDocument();
  const checkbox = await screen.findByRole("checkbox", { name: "Show available" });
  await waitFor(() => expect(checkbox).toBeEnabled());
  expect(checkbox).not.toBeChecked();
  fireEvent.click(checkbox);
  expect(screen.queryByText("Owned Mid")).not.toBeInTheDocument();
  expect(screen.queryByText("Unknown Mid")).not.toBeInTheDocument();
  expect(screen.getByText("Available Mid")).toBeInTheDocument();
  expect(screen.getByText("Available Def")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "MID" }));
  expect(screen.queryByText("Available Def")).not.toBeInTheDocument();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "mid" } });
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  expect(rows).toHaveLength(2);
  expect(within(rows[1]).getByText("Available Mid")).toBeInTheDocument();
  fireEvent.click(checkbox);
  expect(screen.getByText("Owned Mid")).toBeInTheDocument();
});

it("does not offer an availability filter when ownership fails", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.stubGlobal("fetch", vi.fn(async (url) => {
    if (url.startsWith("/predictions")) {
      return { ok: true, json: async () => ({ data: [{ id: 1, web_name: "Player", position: "MID" }] }) };
    }
    if (url.startsWith("/draft/player-fixtures")) {
      return { ok: true, json: async () => ({ data: {} }) };
    }
    return { ok: false, status: 503 };
  }));

  render(<PlayersPage eventId={1} leagueId={55} />);
  expect(await screen.findByText("Player")).toBeInTheDocument();
  expect(await screen.findByText(/ownership unavailable/i)).toBeInTheDocument();
  expect(screen.getByRole("checkbox", { name: "Show available" })).toBeDisabled();
});

it("does not reuse ownership from a different league", async () => {
  let finishSecondLeague;
  vi.stubGlobal("fetch", vi.fn(async (url) => {
    if (url.startsWith("/predictions")) {
      return { ok: true, json: async () => ({ data: [{ id: 1, web_name: "Player", position: "MID" }] }) };
    }
    if (url.startsWith("/draft/player-fixtures")) {
      return { ok: true, json: async () => ({ data: {} }) };
    }
    if (url.endsWith("league_id=55")) {
      return { ok: true, json: async () => ({ data: [{ element: 1, owner: null }] }) };
    }
    return new Promise((resolve) => { finishSecondLeague = resolve; });
  }));

  const entries = [{ entry_id: 42, entry_name: "Other team" }];
  const { rerender } = render(<PlayersPage eventId={1} leagueId={55} leagueEntries={entries} />);
  const checkbox = screen.getByRole("checkbox", { name: "Show available" });
  await waitFor(() => expect(checkbox).toBeEnabled());
  fireEvent.click(checkbox);
  expect(await screen.findByText("Player")).toBeInTheDocument();

  rerender(<PlayersPage eventId={1} leagueId={56} leagueEntries={entries} />);
  expect(screen.queryByText("Player")).not.toBeInTheDocument();
  finishSecondLeague({
    ok: true,
    json: async () => ({ data: [{ element: 1, owner: 42 }] }),
  });
  fireEvent.click(checkbox);
  expect(screen.getByText("Player")).toBeInTheDocument();
  expect(await screen.findByText("Other team")).toBeInTheDocument();
  fireEvent.click(checkbox);
  expect(screen.queryByText("Player")).not.toBeInTheDocument();
});

it("shows fixture labels and difficulty for all players, including players outside the selected squad", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url) => ({
    ok: true,
    json: async () => url.startsWith("/predictions")
      ? { data: [
          { id: 1, web_name: "Home Player", position: "MID", pred_total_points: 5 },
          { id: 2, web_name: "Away Player", position: "DEF", pred_total_points: 4 },
          { id: 3, web_name: "Blank Player", position: "FWD", pred_total_points: 3 },
        ] }
      : { data: {
          1: { next_opponent: "Liverpool (H)", next_match_difficulty: 5 },
          2: { next_opponent: "Arsenal (A)", next_match_difficulty: 2 },
          3: { next_opponent: null, next_match_difficulty: null },
        } },
  })));

  render(<PlayersPage eventId={7} />);
  expect(await screen.findByRole("columnheader", { name: "Next Opponent" })).toBeInTheDocument();
  expect(await screen.findByText("Liverpool (H)")).toHaveStyle({ backgroundColor: "#cc3232" });
  expect(screen.getByText("Arsenal (A)")).toHaveStyle({ backgroundColor: "#99c140" });
  const blankRow = screen.getByText("Blank Player").closest("tr");
  expect(within(blankRow).getAllByRole("cell")[4].textContent).toBe("");
  expect(fetch).toHaveBeenCalledWith("/draft/player-fixtures?event_id=7");
});

it("keeps predictions visible when fixture loading fails and retries fixtures", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  let fixtureAttempts = 0;
  vi.stubGlobal("fetch", vi.fn(async (url) => {
    if (url.startsWith("/predictions")) {
      return { ok: true, json: async () => ({ data: [{ id: 1, web_name: "Player", position: "MID" }] }) };
    }
    fixtureAttempts += 1;
    return fixtureAttempts === 1
      ? { ok: false, status: 503 }
      : { ok: true, json: async () => ({ data: { 1: { next_opponent: "Arsenal (H)" } } }) };
  }));

  render(<PlayersPage eventId={7} />);
  expect(await screen.findByText("Player")).toBeInTheDocument();
  expect(await screen.findByText(/Fixtures unavailable/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Retry fixtures" }));
  expect(await screen.findByText("Arsenal (H)")).toBeInTheDocument();
  expect(screen.queryByText(/Fixtures unavailable/)).not.toBeInTheDocument();
});

it("does not display stale fixtures after changing gameweek", async () => {
  let finishOldFixtures;
  vi.stubGlobal("fetch", vi.fn(async (url) => {
    if (url.startsWith("/predictions")) {
      return { ok: true, json: async () => ({ data: [{ id: 1, web_name: "Player", position: "MID" }] }) };
    }
    if (url.endsWith("event_id=7")) {
      return new Promise((resolve) => { finishOldFixtures = resolve; });
    }
    return { ok: true, json: async () => ({ data: { 1: { next_opponent: "Chelsea (A)" } } }) };
  }));

  const { rerender } = render(<PlayersPage eventId={7} />);
  expect(await screen.findByText("Player")).toBeInTheDocument();
  rerender(<PlayersPage eventId={8} />);
  expect(await screen.findByText("Chelsea (A)")).toBeInTheDocument();
  await act(async () => {
    finishOldFixtures({
      ok: true,
      json: async () => ({ data: { 1: { next_opponent: "Arsenal (H)" } } }),
    });
  });
  expect(screen.queryByText("Arsenal (H)")).not.toBeInTheDocument();
  expect(screen.getByText("Chelsea (A)")).toBeInTheDocument();
});
