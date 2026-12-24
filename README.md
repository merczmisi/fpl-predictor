# FPL Draft

Small utilities for computing expected Fantasy Premier League draft points.

See agent guidance: [AGENTS.md](AGENTS.md)

## Public team and league use

Open `http://127.0.0.1:8000` and enter the public Draft team ID. A Draft team ID
is a public identifier for an FPL Draft entry; it is not proof that the person
using the app owns or controls that team.

The Draft team ID and Draft league ID are different identifiers:

- The team ID identifies one team entry.
- The league ID identifies the Draft league containing teams.
- Entering a team ID can discover its leagues. When a team belongs to multiple
  leagues, select or provide the Draft league ID explicitly.

The team view shows a **suggested lineup**. It uses the current public squad and
predicted points to suggest a lineup; it does not claim to reproduce the
manager's actual selection.

League Results use published gameweek selections and automatic substitutions.
These historical selections remain separate from suggested lineups.

Public team and league views do not require FPL login. Obsolete browser
authentication state is optional and never deleted automatically. Existing
state is normally stored in `~/.fpl-playwright`; remove that directory manually
only if you want to discard old login state.
