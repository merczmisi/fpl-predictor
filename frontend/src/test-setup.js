import '@testing-library/jest-dom';
import { afterEach } from "vitest";

const storage = new Map();

if (typeof window !== "undefined") {
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    value: {
      getItem(key) {
        return storage.has(String(key)) ? storage.get(String(key)) : null;
      },
      setItem(key, value) {
        storage.set(String(key), String(value));
      },
      removeItem(key) {
        storage.delete(String(key));
      },
    },
  });
}

afterEach(() => {
  storage.delete("fpl-draft.team-id");
  storage.delete("fpl-draft.league-id");
});
