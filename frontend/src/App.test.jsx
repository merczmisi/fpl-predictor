import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./TeamPitch", () => ({
  default: ({ starting, subs }) => (
    <div data-testid="pitch">{[...starting, ...subs].map((player) => player.web_name).join(", ")}</div>
  ),
}));
vi.mock("./PlayersPage", () => ({ default: () => null }));
vi.mock("./LeaguePage", () => ({ default: () => null }));

function response(body) {
  return { ok: true, json: async () => body };
}

function squad(name) {
  return {
    data: [{ id: 1, web_name: name, element_type: 1, expected_points: 5 }],
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("public team selection", () => {
  it.each([false, true])("uses public squads with connected=%s", async (connected) => {
    const fetchMock = vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected });
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: false });
      }
      if (url === "/draft/resolve?entry_id=123") {
        return response({
          entry_id: 123,
          entry_name: "Alpha",
          selected_league_id: 99,
          leagues: [{ league_id: 99, league_name: "League 99" }],
          league_entries: [
            { entry_id: 123, entry_name: "Alpha" },
            { entry_id: 456, entry_name: "Beta" },
          ],
        });
      }
      if (url === "/draft/squad?entry_id=123&league_id=99&event_id=4") {
        return response(squad("Alpha Player"));
      }
      if (url === "/draft/squad?entry_id=456&league_id=99&event_id=4") {
        return response(squad("Beta Player"));
      }
      throw new Error(`Unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Alpha Player"));
    const beta = screen.getByRole("button", { name: "Beta" });
    expect(screen.queryByRole("button", { name: "Alpha" })).not.toBeInTheDocument();

    fireEvent.click(beta);
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Beta Player"));
    fireEvent.click(screen.getByRole("button", { name: "My team" }));
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Alpha Player"));

    expect(fetchMock.mock.calls.filter(([url]) => url.startsWith("/draft/squad?"))).toEqual([
      ["/draft/squad?entry_id=123&league_id=99&event_id=4"],
      ["/draft/squad?entry_id=456&league_id=99&event_id=4"],
      ["/draft/squad?entry_id=123&league_id=99&event_id=4"],
    ]);
    expect(fetchMock.mock.calls.some(([url]) => url.includes("55729") || url.startsWith("/expected_points"))).toBe(false);
  });

  it("discards an old squad response after the selected league changes", async () => {
    let finishOldSquad;
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected: false });
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: false });
      }
      if (url.startsWith("/draft/resolve?")) {
        const entryId = Number(new URLSearchParams(url.split("?")[1]).get("entry_id"));
        const leagueId = entryId === 123 ? 99 : 100;
        return response({
          entry_id: entryId,
          entry_name: `Team ${entryId}`,
          selected_league_id: leagueId,
          leagues: [{ league_id: leagueId, league_name: `League ${leagueId}` }],
          league_entries: [
            { entry_id: entryId, entry_name: `Team ${entryId}` },
            { entry_id: leagueId + 1000, entry_name: `Opponent ${leagueId}` },
          ],
        });
      }
      if (url === "/draft/squad?entry_id=123&league_id=99&event_id=4") {
        return new Promise((resolve) => { finishOldSquad = resolve; });
      }
      if (url === "/draft/squad?entry_id=789&league_id=100&event_id=4") {
        return response(squad("New Player"));
      }
      throw new Error(`Unexpected request: ${url}`);
    }));
    render(<App />);

    const input = screen.getByLabelText("Draft team ID");
    fireEvent.change(input, { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));
    await waitFor(() => expect(finishOldSquad).toBeDefined());
    expect(screen.getByRole("button", { name: "Opponent 99" })).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "789" } });
    expect(screen.queryByRole("button", { name: "Opponent 99" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("New Player"));
    expect(screen.getByRole("button", { name: "Opponent 100" })).toBeInTheDocument();

    await act(async () => finishOldSquad(response(squad("Old Player"))));
    expect(screen.queryByText("Old Player")).not.toBeInTheDocument();
    expect(screen.getByTestId("pitch")).toHaveTextContent("New Player");
  });

  it("keeps the gameweek error visible after resolving a team", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected: false });
      if (url === "/game_state") return { ok: false, status: 502 };
      if (url === "/draft/resolve?entry_id=123") {
        return response({
          entry_id: 123,
          entry_name: "Alpha",
          selected_league_id: 99,
          leagues: [{ league_id: 99, league_name: "League 99" }],
          league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
        });
      }
      throw new Error(`Unexpected request: ${url}`);
    }));
    render(<App />);

    await screen.findByText("Request failed with status 502");
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));

    await screen.findByRole("button", { name: "My team" });
    expect(screen.getByText("Request failed with status 502")).toBeInTheDocument();
  });
});
