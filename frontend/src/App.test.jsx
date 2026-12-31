import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

vi.mock("./TeamPitch", () => ({
  default: ({ starting, subs, tradedPlayers, isActualLineup }) => (
    <div data-testid="pitch">
      <span>{isActualLineup ? "Actual lineup" : "Suggested lineup"}</span>
      {[...starting, ...subs].map((player) => (
        <span key={player.id}>
          {player.web_name} {tradedPlayers[player.id]?.traded_with_name}
        </span>
      ))}
    </div>
  ),
}));
vi.mock("./PlayersPage", () => ({ default: () => null }));
vi.mock("./LeaguePage", () => ({
  default: ({ leagueId }) => <div data-testid="league-page">League ID: {leagueId}</div>,
}));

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
  it("shows actual picks in API order while the current event is open", async () => {
    const fetchMock = vi.fn(async (url) => {
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: false });
      }
      if (url === "/draft/resolve?entry_id=123") {
        return response({
          entry_id: 123,
          entry_name: "Alpha",
          selected_league_id: 99,
          leagues: [{ league_id: 99, league_name: "League 99" }],
          league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
        });
      }
      if (url.startsWith("/draft/squad?")) {
        return response({
          data: [
            { id: 1, web_name: "Keeper", element_type: 1, expected_points: 5 },
            { id: 2, web_name: "Defender", element_type: 2, expected_points: 4 },
            { id: 3, web_name: "Bench", element_type: 3, expected_points: 3 },
          ],
        });
      }
      if (url === "/draft/lineup?entry_id=123&event_id=4") {
        return response({
          data: [
            { element: 2, position: 1 },
            { element: 1, position: 2 },
            { element: 3, position: 12 },
          ],
        });
      }
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));

    await waitFor(() => {
      expect(screen.getByTestId("pitch").textContent).toContain("Defender");
      expect(fetchMock).toHaveBeenCalledWith("/draft/lineup?entry_id=123&event_id=4");
    });
    expect(screen.getByTestId("pitch")).toHaveTextContent("Actual lineup");
    expect(screen.getByTestId("pitch").textContent.indexOf("Defender"))
      .toBeLessThan(screen.getByTestId("pitch").textContent.indexOf("Keeper"));
  });

  it("does not request or expose FPL login", async () => {
    const fetchMock = vi.fn(async (url) => {
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: false });
      }
      throw new Error(`Unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/game_state"));
    expect(screen.queryByRole("button", { name: /connect fpl/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/FPL account/i)).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url.startsWith("/auth/"))).toBe(false);
  });

  it("does not overwrite remembered team when viewing another team", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected: false });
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
      if (url.startsWith("/draft/squad?")) return response(squad("Alpha Player"));
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    const teamSelect = await screen.findByRole("combobox", { name: "Select team:" });

    fireEvent.change(teamSelect, { target: { value: "456" } });
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Alpha Player"));

    expect(window.localStorage.getItem("fpl-draft.team-id")).toBe("123");
    expect(window.localStorage.getItem("fpl-draft.league-id")).toBe("99");
  });

  it("shows the landing page until resolution and returns to it when changing team", async () => {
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
          league_entries: [{ entry_id: entryId, entry_name: `Team ${entryId}` }],
        });
      }
      if (url.startsWith("/draft/squad?")) return response(squad("Player"));
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    for (const name of ["Teams", "Players", "League", "Change team"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
    expect(screen.getByText("Where's my ID?")).toBeInTheDocument();
    expect(screen.getByText("Points")).not.toBeVisible();
    fireEvent.click(screen.getByText("Where's my ID?"));
    expect(screen.getByRole("link", { name: "draft.premierleague.com" }))
      .toHaveAttribute("href", "https://draft.premierleague.com");
    expect(screen.getByText("Points").tagName).toBe("STRONG");
    expect(screen.getByText("299995").tagName).toBe("MARK");
    expect(screen.getByText("299995").parentElement)
      .toHaveTextContent("draft.premierleague.com/entry/299995/event/11");
    expect(screen.getByText("Points")).toBeVisible();

    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    await screen.findByRole("button", { name: "Change team" });
    expect(screen.getByRole("heading", { level: 1, name: "League 99" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Draft team ID")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "REVEAL MY TEAM" })).not.toBeInTheDocument();
    const menu = screen.getByRole("navigation", { name: "Main menu" });
    expect(within(menu).getAllByRole("button").map((button) => button.textContent))
      .toEqual(["Teams", "Players", "League", "Change team"]);
    const toggle = screen.getByRole("button", { name: /Menu/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(within(menu).getByRole("button", { name: "Players" }));
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(within(menu).getByRole("button", { name: "Players" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "League" }));
    expect(await screen.findByTestId("league-page")).toHaveTextContent("League ID: 99");
    expect(screen.getByRole("heading", { level: 1, name: "League 99" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Change team" }));
    expect(screen.queryByTestId("league-page")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "League" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Draft team ID")).toHaveValue("123");
    expect(fetch.mock.calls.filter(([url]) => url.startsWith("/draft/resolve?"))).toHaveLength(1);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "789" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    await screen.findByRole("button", { name: "Change team" });
    expect(screen.getByRole("heading", { level: 1, name: "League 100" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Teams" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "League" }));
    expect(await screen.findByTestId("league-page")).toHaveTextContent("League ID: 100");
  });

  it("keeps navigation hidden until a discovered league is selected", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: true });
      }
      if (url === "/draft/resolve?entry_id=123") {
        return response({
          entry_id: 123,
          leagues: [
            { league_id: 99, league_name: "First" },
            { league_id: 100, league_name: "Second" },
          ],
          selected_league_id: null,
        });
      }
      if (url === "/draft/resolve?entry_id=123&league_id=99") {
        return response({
          entry_id: 123,
          entry_name: "Alpha",
          leagues: [
            { league_id: 100, league_name: "Second" },
            { league_id: 99, league_name: "First" },
          ],
          selected_league_id: 99,
          league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
        });
      }
      if (url.startsWith("/draft/squad?")) return response(squad("Player"));
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    const firstLeague = await screen.findByRole("button", { name: "First (99)" });
    expect(screen.queryByRole("button", { name: "League" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Teams" })).not.toBeInTheDocument();
    fireEvent.click(firstLeague);
    expect(await screen.findByRole("button", { name: "League" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "First" })).toBeInTheDocument();
  });

  it("keeps navigation hidden when team resolution fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: true });
      }
      if (url.startsWith("/draft/resolve?")) {
        return { ok: false, status: 404, json: async () => ({ detail: "Team not found" }) };
      }
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    expect(await screen.findByText("Team not found")).toBeInTheDocument();
    for (const name of ["Teams", "Players", "League", "Change team"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("restores a saved team without showing navigation before resolution completes", async () => {
    window.localStorage.setItem("fpl-draft.team-id", "123");
    window.localStorage.setItem("fpl-draft.league-id", "99");
    let finishResolution;
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: true });
      }
      if (url === "/draft/resolve?entry_id=123&league_id=99") {
        return new Promise((resolve) => { finishResolution = resolve; });
      }
      if (url.startsWith("/draft/squad?")) return response(squad("Player"));
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    expect(screen.queryByRole("button", { name: "Teams" })).not.toBeInTheDocument();
    await act(async () => finishResolution(response({
      entry_id: 123,
      entry_name: "Alpha",
      leagues: [{ league_id: 99, league_name: "First" }],
      selected_league_id: 99,
      league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
    })));
    expect(screen.getByRole("button", { name: "Teams" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Draft team ID")).not.toBeInTheDocument();
  });

  it("shows trade details for the selected public team and league", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected: false });
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: false });
      }
      if (url === "/draft/resolve?entry_id=123") {
        return response({
          entry_id: 123,
          entry_name: "Alpha",
          selected_league_id: 99,
          leagues: [{ league_id: 99, league_name: "League 99" }],
          league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
        });
      }
      if (url === "/draft/squad?entry_id=123&league_id=99&event_id=4") {
        return response(squad("Alpha Player"));
      }
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url === "/draft/trades?entry_id=123&league_id=99") {
        return response({ data: [{ player_id: 1, traded_with_name: "Former Player" }] });
      }
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));

    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Former Player"));
  });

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
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Alpha Player"));
    const teamSelect = screen.getByRole("combobox", { name: "Select team:" });
    expect(teamSelect).toHaveValue("123");
    expect(within(teamSelect).getAllByRole("option").map((option) => option.textContent))
      .toEqual(["Alpha (My team)", "Beta"]);

    fireEvent.change(teamSelect, { target: { value: "456" } });
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Beta Player"));
    expect(teamSelect).toHaveValue("456");
    fireEvent.change(teamSelect, { target: { value: "123" } });
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Alpha Player"));
    expect(teamSelect).toHaveValue("123");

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
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url.startsWith("/draft/trades?")) return response({ data: [] });
      throw new Error(`Unexpected request: ${url}`);
    }));
    render(<App />);

    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    await waitFor(() => expect(finishOldSquad).toBeDefined());
    expect(screen.getByRole("option", { name: "Opponent 99" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Change team" }));
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "789" } });
    expect(screen.queryByRole("option", { name: "Opponent 99" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("New Player"));
    expect(screen.getByRole("option", { name: "Opponent 100" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Select team:" })).toHaveValue("789");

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
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));

    await screen.findByRole("combobox", { name: "Select team:" });
    expect(screen.getByText("Request failed with status 502")).toBeInTheDocument();
    expect(screen.getByText("Temporary API failure. Retry in a moment.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry gameweek" })).toBeInTheDocument();
  });

  it("shows retry guidance for hosted rate limiting", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/game_state") {
        return {
          ok: false,
          status: 429,
          headers: { get: () => "30" },
          json: async () => ({ detail: "Too many requests." }),
        };
      }
      throw new Error(`Unexpected request: ${url}`);
    }));
    render(<App />);

    expect(await screen.findByText("Too many requests. Retry in 30 seconds.")).toBeInTheDocument();
  });

  it("discards trade details from a previously viewed team", async () => {
    let finishOldTrades;
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected: false });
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
      if (url.startsWith("/draft/squad?")) return response(squad("Current Player"));
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url === "/draft/trades?entry_id=123&league_id=99") {
        return new Promise((resolve) => { finishOldTrades = resolve; });
      }
      if (url === "/draft/trades?entry_id=456&league_id=99") {
        return response({ data: [{ player_id: 1, traded_with_name: "Beta Trade" }] });
      }
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    await waitFor(() => expect(finishOldTrades).toBeDefined());

    fireEvent.change(screen.getByRole("combobox", { name: "Select team:" }), { target: { value: "456" } });
    await waitFor(() => expect(screen.getByTestId("pitch")).toHaveTextContent("Beta Trade"));
    await act(async () => finishOldTrades(response({
      data: [{ player_id: 1, traded_with_name: "Old Trade" }],
    })));

    expect(screen.getByTestId("pitch")).toHaveTextContent("Beta Trade");
    expect(screen.getByTestId("pitch")).not.toHaveTextContent("Old Trade");
  });

  it("shows a trade error without hiding the squad", async () => {
    let tradeRequests = 0;
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url === "/auth/status") return response({ connected: false });
      if (url === "/game_state") {
        return response({ current_event: 4, next_event: 5, current_event_finished: false });
      }
      if (url === "/draft/resolve?entry_id=123") {
        return response({
          entry_id: 123,
          entry_name: "Alpha",
          selected_league_id: 99,
          leagues: [{ league_id: 99, league_name: "League 99" }],
          league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
        });
      }
      if (url.startsWith("/draft/squad?")) return response(squad("Alpha Player"));
      if (url.startsWith("/draft/lineup?")) {
        return response({ data: [{ element: 1, position: 1 }] });
      }
      if (url.startsWith("/draft/trades?")) {
        tradeRequests += 1;
        if (tradeRequests === 1) {
          return { ok: false, status: 502, json: async () => ({ detail: "Draft API unavailable" }) };
        }
        return response({ data: [] });
      }
      throw new Error(`Unexpected request: ${url}`);
    }));

    render(<App />);
    fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));

    expect(await screen.findByText("Trade details unavailable: Draft API unavailable")).toBeInTheDocument();
    expect(screen.getByTestId("pitch")).toHaveTextContent("Alpha Player");
    fireEvent.click(screen.getByRole("button", { name: "Retry trade details" }));
    await waitFor(() => expect(tradeRequests).toBe(2));
  });
});
