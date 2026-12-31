import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { it, vi } from "vitest";
import TeamPitch from "./TeamPitch";

it("labels the pitch as a suggested lineup", () => {
  const starting = [{ id: 1, web_name: "Player", element_type: 1, expected_points: 5, raw: {} }];

  render(<TeamPitch starting={starting} subs={[]} />);

  expect(screen.getByText("Suggested lineup")).toBeInTheDocument();
});

it("labels the pitch as an actual lineup when selected picks are shown", () => {
  const starting = [{ id: 1, web_name: "Player", element_type: 1, expected_points: 5, raw: {} }];

  render(<TeamPitch starting={starting} subs={[]} isActualLineup />);

  expect(screen.getByText("Actual lineup")).toBeInTheDocument();
});

it("sizes every details box to the tallest one", () => {
  const offsetHeight = vi
    .spyOn(HTMLElement.prototype, "offsetHeight", "get")
    .mockImplementation(function () { return this.textContent.includes("Tall") ? 80 : 50; });
  const starting = ["Short", "Tall"].map((web_name, id) => (
    { id, web_name, element_type: 2, expected_points: 5, raw: {} }
  ));
  const subs = [];
  try {
    const { container } = render(<TeamPitch starting={starting} subs={subs} />);

    expect(container.querySelector(".pitch").style.getPropertyValue("--details-height")).toBe("80px");
  } finally {
    offsetHeight.mockRestore();
  }
});

it("updates an open player dialog when trade details arrive", () => {
  const originalShowModal = HTMLDialogElement.prototype.showModal;
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  const starting = [{ id: 1, web_name: "Player", element_type: 1, expected_points: 5, raw: {} }];
  const subs = [];
  try {
    const { rerender } = render(<TeamPitch starting={starting} subs={subs} />);

    fireEvent.click(screen.getByRole("button", { name: "Show info for Player" }));
    expect(screen.queryByText("Traded for")).not.toBeInTheDocument();

    rerender(<TeamPitch starting={starting} subs={subs} tradedPlayers={{ 1: { traded_with_name: "Former Player" } }} />);
    expect(screen.getByText("Traded for")).toBeInTheDocument();
    expect(screen.getByText("Former Player")).toBeInTheDocument();
  } finally {
    HTMLDialogElement.prototype.showModal = originalShowModal;
  }
});
