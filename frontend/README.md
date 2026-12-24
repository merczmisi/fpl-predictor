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
