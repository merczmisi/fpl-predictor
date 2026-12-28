# Frontend Starter (React)

This file describes a minimal React development flow that calls the FastAPI backend at `http://localhost:8000`.

Create a new app with Vite (recommended) or Create React App:

```bash
# with npm + Vite + React
npm create vite@latest frontend -- --template react
cd frontend
npm install
npm run dev
```

Example fetch snippet to call the backend (use in a component):

```js
// Fetch expected points for a public Draft squad
async function fetchExpectedPoints(entryId, leagueId, eventId) {
  const res = await fetch(`http://localhost:8000/draft/squad?entry_id=${entryId}&league_id=${leagueId}&event_id=${eventId}`);
  if (!res.ok) throw new Error(`Request failed with status ${res.status}`);
  const body = await res.json();
  return body.data; // array of player records
}

// Example usage in React (pseudo-code)
// const [players, setPlayers] = useState([])
// useEffect(() => { fetchExpectedPoints(293299, 55729, 4).then(setPlayers) }, [])
```

Frontends should query the `webapi` endpoints rather than calling external FPL APIs directly. Public Draft views do not require authentication.

Use the public Draft team ID as `entry_id`. It is not a Classic FPL team ID, a
Draft league ID, or proof of team ownership. Use `league_id` for the Draft
league that contains the team. When team resolution discovers multiple leagues,
the UI or API caller must require an explicit league selection.
The landing page includes instructions for finding the team ID. After resolution,
use **Change team** to return to the landing page and select another team.

Label current-squad output as a suggested lineup. The Draft event-pick and
prediction data can suggest a lineup, but they do not represent the manager's
confirmed current selection. Historical league views must continue to use
published gameweek selections and automatic substitutions.
