import React from "react";

// FDR 1 (easy) -> green, FDR 5 (difficult) -> red
const DIFFICULTY_COLORS = {
  1: "#2dc937",
  2: "#99c140",
  3: "#e7b416",
  4: "#db7b2b",
  5: "#cc3232",
};

export default function NextOpponent({ opponent, difficulty }) {
  return (
    <span
      style={{
        backgroundColor: DIFFICULTY_COLORS[Number(difficulty)] || "transparent",
        padding: "2px 6px",
        borderRadius: "4px",
      }}
    >
      {opponent}
    </span>
  );
}
