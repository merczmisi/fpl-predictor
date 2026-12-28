import React from "react";
import { act, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LandingPage from "./LandingPage";

describe("LandingPage", () => {
  it("shows the requested landing content and entry form", () => {
    render(<LandingPage autoResolve={false} />);

    expect(screen.getByRole("heading", { name: "Making Bad Decisions Look Scientific." })).toBeInTheDocument();
    expect(screen.getByText("Expected points, team analytics and league statistics.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "REVEAL MY TEAM" })).toBeInTheDocument();
    expect(screen.getByText("Unofficial analytics. Officially judging your mates.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "League Statistics" })).toBeInTheDocument();
  });

  it("rotates one team every five seconds and stops on unmount", () => {
    vi.useFakeTimers();
    try {
      const { unmount } = render(<LandingPage autoResolve={false} />);
      const section = screen.getByRole("region", { name: "APP USED BY QUESTIONABLE MANAGERS" });
      const names = [
        "Zsinagóga Angyalai",
        "Zalaegerszeg",
        "Hated Winners",
        "De Ligt-ful team",
        "AsztalonVilla",
        "Hatul Kullogok",
        "Zsinagóga Angyalai",
      ];
      expect(within(section).getByText(names[0], { exact: false })).toBeInTheDocument();
      act(() => vi.advanceTimersByTime(4999));
      expect(within(section).getByText(names[0], { exact: false })).toBeInTheDocument();
      names.slice(1).forEach((name, index) => {
        act(() => vi.advanceTimersByTime(index === 0 ? 1 : 5000));
        expect(within(section).getByText(name, { exact: false })).toBeInTheDocument();
        expect(within(section).queryByText(names[index], { exact: false })).not.toBeInTheDocument();
      });
      unmount();
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });
});
