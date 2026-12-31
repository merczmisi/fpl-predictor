import React from "react";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import PublicTeamResolver from "./PublicTeamResolver";

describe("PublicTeamResolver", () => {
  it("labels the team input and shows a placeholder", () => {
    render(<PublicTeamResolver autoResolve={false} />);
    expect(screen.getByLabelText("Draft team ID")).toHaveAttribute("placeholder", "e.g. 299995");
  });

  it("remembers a resolved team and league on the next visit", async () => {
    window.localStorage.removeItem("fpl-draft.team-id");
    window.localStorage.removeItem("fpl-draft.league-id");
    vi.stubGlobal("fetch", vi.fn(async (url) => ({
      ok: true,
      json: async () => ({
        entry_id: Number(new URLSearchParams(url.split("?")[1]).get("entry_id")),
        entry_name: "Alpha",
        leagues: [{ league_id: 99, league_name: "League 99" }],
        selected_league_id: 99,
        league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
      }),
    })));

    try {
      const firstVisit = render(<PublicTeamResolver />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      await screen.findByText(/League 99/);

      expect(window.localStorage.getItem("fpl-draft.team-id")).toBe("123");
      expect(window.localStorage.getItem("fpl-draft.league-id")).toBe("99");

      firstVisit.unmount();
      render(<PublicTeamResolver />);
      expect(await screen.findByText(/League 99/)).toBeInTheDocument();
      expect(fetch).toHaveBeenCalledWith("/draft/resolve?entry_id=123&league_id=99");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("shows clear Draft team guidance and selects one discovered league", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true,
      json: async () => ({
        entry_id: 123,
        entry_name: "Alpha",
        leagues: [{ league_id: 55729, league_name: "Test League" }],
        selected_league_id: 55729,
        league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
      }),
    })));

    try {
      render(<PublicTeamResolver />);
      expect(screen.getByText("Enter your FPL Draft entry ID!")).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));

      expect(await screen.findByText(/Test League/)).toBeInTheDocument();
      expect(screen.queryByText(/FPL account/i)).not.toBeInTheDocument();
      expect(screen.queryByLabelText("Draft league ID")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Use league" })).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("does not offer manual league entry when discovery fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: false,
      status: 422,
      json: async () => ({ detail: "Automatic league discovery is unavailable." }),
    })));

    try {
      render(<PublicTeamResolver />);
      expect(screen.queryByLabelText("Draft league ID")).not.toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      expect(await screen.findByText(/Automatic league discovery is unavailable/i)).toBeInTheDocument();
      expect(screen.queryByLabelText("Draft league ID")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Use league" })).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("reports a missing selected league name instead of resolving", async () => {
    const onResolved = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true,
      json: async () => ({
        entry_id: 123,
        selected_league_id: 99,
        leagues: [{ league_id: 100, league_name: "Other League" }],
        league_entries: [{ entry_id: 123 }],
      }),
    })));

    try {
      render(<PublicTeamResolver autoResolve={false} onResolved={onResolved} />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      expect(await screen.findByText("Malformed Draft league name in resolution response.")).toBeInTheDocument();
      expect(onResolved).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("shows explicit choices for multiple discovered leagues", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => {
      if (url.includes("league_id=")) {
        return {
          ok: true,
          json: async () => ({
            entry_id: 123,
            leagues: [{ league_id: 99, league_name: "Chosen League" }],
            selected_league_id: 99,
            league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
          }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          entry_id: 123,
          leagues: [
            { league_id: 99, league_name: "Chosen League" },
            { league_id: 100, league_name: "Other League" },
          ],
          selected_league_id: null,
        }),
      };
    }));

    try {
      render(<PublicTeamResolver />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      fireEvent.click(await screen.findByRole("button", { name: "Chosen League (99)" }));
      expect(await screen.findByText(/Chosen League/)).toBeInTheDocument();
      expect(screen.queryByLabelText("Draft league ID")).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("keeps manual league entry available while editing after multiple leagues are discovered", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url) => ({
      ok: true,
      json: async () => url.includes("league_id=")
        ? {
            entry_id: 123,
            leagues: [{ league_id: 99, league_name: "Chosen League" }],
            selected_league_id: 99,
            league_entries: [{ entry_id: 123, entry_name: "Alpha" }],
          }
        : {
            entry_id: 123,
            leagues: [
              { league_id: 99, league_name: "Chosen League" },
              { league_id: 100, league_name: "Other League" },
            ],
            selected_league_id: null,
          },
    })));

    try {
      render(<PublicTeamResolver />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      await screen.findByRole("button", { name: "Chosen League (99)" });
      const leagueInput = screen.getByLabelText("Draft league ID");
      expect(leagueInput).toHaveAttribute("placeholder", "Draft league ID");
      fireEvent.click(screen.getByRole("button", { name: "Use league" }));
      expect(screen.getByText("Enter a valid positive Draft league ID.")).toBeInTheDocument();
      fireEvent.change(leagueInput, { target: { value: "99" } });
      expect(screen.getByLabelText("Draft league ID")).toHaveValue("99");
      fireEvent.click(screen.getByRole("button", { name: "Use league" }));
      expect(await screen.findByText(/Selected: Chosen League/)).toBeInTheDocument();
      expect(fetch).toHaveBeenCalledWith("/draft/resolve?entry_id=123&league_id=99");
      expect(screen.queryByLabelText("Draft league ID")).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("hides manual league entry when the team ID changes", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true,
      json: async () => ({
        entry_id: 123,
        leagues: [
          { league_id: 99, league_name: "First League" },
          { league_id: 100, league_name: "Second League" },
        ],
        selected_league_id: null,
      }),
    })));

    try {
      render(<PublicTeamResolver />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      expect(await screen.findByLabelText("Draft league ID")).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "456" } });
      expect(screen.queryByLabelText("Draft league ID")).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("clears stale team selection before a resolution finishes", async () => {
    const onSelectionChanging = vi.fn();
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));

    try {
      render(<PublicTeamResolver onSelectionChanging={onSelectionChanging} />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
      expect(onSelectionChanging).toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("ignores an old resolution after the team ID changes", async () => {
    const onResolved = vi.fn();
    let finishRequest;
    vi.stubGlobal("fetch", vi.fn(() => new Promise((resolve) => {
      finishRequest = resolve;
    })));

    render(<PublicTeamResolver onResolved={onResolved} />);
    const input = screen.getByLabelText("Draft team ID");
    fireEvent.change(input, { target: { value: "123" } });
    fireEvent.click(screen.getByRole("button", { name: "REVEAL MY TEAM" }));
    fireEvent.change(input, { target: { value: "456" } });

    await act(async () => finishRequest({
      ok: true,
      json: async () => ({
        entry_id: 123,
        selected_league_id: 99,
        leagues: [{ league_id: 99, league_name: "Old league" }],
        league_entries: [{ entry_id: 123 }],
      }),
    }));
    expect(onResolved).not.toHaveBeenCalled();
    expect(screen.queryByText(/Old league/)).not.toBeInTheDocument();
  });
});
