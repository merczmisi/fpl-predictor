import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
  vi.stubGlobal("fetch", vi.fn(async (url) => url.startsWith("/predictions")
    ? { ok: true, json: async () => ({ data: [{ id: 1, web_name: "Player", position: "MID" }] }) }
    : { ok: false, status: 503 }));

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
