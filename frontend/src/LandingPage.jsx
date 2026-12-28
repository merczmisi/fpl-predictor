import React, { useEffect, useState } from "react";
import PublicTeamResolver from "./PublicTeamResolver";

const teams = [
  { emoji: "🪽", name: "Zsinagóga Angyalai", tagline: "Praying for green arrows." },
  { emoji: "🟢", name: "Zalaegerszeg", tagline: "European ambitions, local results." },
  { emoji: "🏆", name: "Hated Winners", tagline: "Hated by everyone. Feared by no one." },
  { emoji: "🧱", name: "De Ligt-ful team", tagline: "Defensively questionable." },
  { emoji: "🦁", name: "AsztalonVilla", tagline: "Living on the edge." },
  { emoji: "📉", name: "Hatul Kullogok", tagline: "At least the name is accurate." },
];

export default function LandingPage({ autoResolve, onResolved, onSelectionChanging }) {
  const [teamIndex, setTeamIndex] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setTeamIndex((index) => (index + 1) % teams.length);
    }, 5000);
    return () => window.clearInterval(timer);
  }, []);

  const team = teams[teamIndex];

  return (
    <main className="landing">
      <section className="landing-hero">
        <h1>Making Bad Decisions{" "}<br />Look Scientific.</h1>
        <p className="landing-intro">Expected points, team analytics and league statistics.</p>
        <p className="landing-description">
          Find out who’s actually good at FPL, who’s just getting lucky, and who’s desperately holding on to past glory.
        </p>
        <PublicTeamResolver
          autoResolve={autoResolve}
          onResolved={onResolved}
          onSelectionChanging={onSelectionChanging}
        />
      </section>

      <section className="landing-managers" aria-labelledby="managers-heading">
        <h2 id="managers-heading">APP USED BY QUESTIONABLE MANAGERS</h2>
        <div className="landing-manager" aria-live="off">
          <div className="landing-manager-content" key={team.name}>
            <p className="landing-manager-name"><span aria-hidden="true">{team.emoji}</span> {team.name}</p>
            <p className="landing-manager-tagline">{team.tagline}</p>
          </div>
        </div>
      </section>

      <section className="landing-features" aria-labelledby="features-heading">
        <h2 id="features-heading">THE NUMBERS BEHIND THE NONSENSE</h2>
        <div className="landing-feature-grid">
          <article>
            <h3>Expected Points</h3>
            <p>What your team should actually score.</p>
          </article>
          <article>
            <h3>League Statistics</h3>
            <p>Who’s outperforming, who’s underperforming, and who’s just lucky.</p>
          </article>
          <article>
            <h3>Team Analytics</h3>
            <p>Dive into the numbers behind every questionable transfer.</p>
          </article>
        </div>
      </section>

      <footer className="landing-footer">Unofficial analytics. Officially judging your mates.</footer>
    </main>
  );
}
