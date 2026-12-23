import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "@testing-library/jest-dom/vitest";
import PublicTeamResolver from "./PublicTeamResolver";

describe("PublicTeamResolver", () => {
  it("shows clear Draft team guidance and selects one discovered league", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true,
      json: async () => ({
        entry_id: 123,
        entry_name: "Alpha",
        leagues: [{ league_id: 55729, league_name: "Test League" }],
        selected_league_id: 55729,
      }),
    })));

    try {
      render(<PublicTeamResolver />);
      expect(screen.getByText("Draft team ID", { selector: "strong" })).toBeInTheDocument();
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));

      expect(await screen.findByText(/Test League/)).toBeInTheDocument();
      expect(screen.queryByText(/FPL account/i)).not.toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("offers league choices and manual fallback", async () => {
    let requestCount = 0;
    vi.stubGlobal("fetch", vi.fn(async () => {
      requestCount += 1;
      if (requestCount === 1) {
        return {
          ok: false,
          status: 422,
          json: async () => ({ detail: "Automatic league discovery is unavailable." }),
        };
      }
      return {
        ok: true,
        json: async () => ({
          entry_id: 123,
          leagues: [{ league_id: 99, league_name: "Manual League" }],
          selected_league_id: 99,
        }),
      };
    }));

    try {
      render(<PublicTeamResolver />);
      fireEvent.change(screen.getByLabelText("Draft team ID"), { target: { value: "123" } });
      fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));
      expect(await screen.findByText(/Automatic league discovery is unavailable/i)).toBeInTheDocument();

      fireEvent.change(screen.getByLabelText("Draft league ID"), { target: { value: "99" } });
      fireEvent.click(screen.getByRole("button", { name: "Use league" }));
      expect(await screen.findByText(/Manual League/)).toBeInTheDocument();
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
      fireEvent.click(screen.getByRole("button", { name: "Resolve team" }));
      fireEvent.click(await screen.findByRole("button", { name: "Chosen League (99)" }));
      expect(await screen.findByText(/Chosen League/)).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
