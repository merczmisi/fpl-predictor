# Use public Draft data without authentication

The app will use a Draft team ID to discover its league and load public Draft data without FPL login or locally stored authentication tokens. The Draft team ID is a public entry identifier, not proof of ownership or account control. Membership is verified against the selected public Draft league, but authentication is not.

Team and league identifiers remain distinct. The team ID identifies an entry; the league ID identifies the Draft league containing that entry. Callers and users must provide or select the league explicitly when automatic discovery is ambiguous.

The team view will instead show a clearly identified suggested lineup that maximizes predicted points from the current squad. It will not claim to show the manager's authenticated current selection. Historical statistics will continue to use published gameweek selections.
