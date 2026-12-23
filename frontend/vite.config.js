import { defineConfig } from "vite";

export default defineConfig({
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./src/test-setup.js"],
    include: ["src/**/*.test.{js,jsx,ts,tsx}"],
  },
  server: {
    proxy: {
      "/auth": "http://127.0.0.1:8000",
      "/expected_points": "http://127.0.0.1:8000",
      "/bootstrap_dynamic_entry_set": "http://127.0.0.1:8000",
      "/game_state": "http://127.0.0.1:8000",
      "/predictions": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/draft": "http://127.0.0.1:8000",
      "/league": "http://127.0.0.1:8000",
      "/traded_players": "http://127.0.0.1:8000",
    },
  },
});

