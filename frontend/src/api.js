export async function apiError(response) {
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  if (response.status === 429) {
    const retryAfter = response.headers?.get?.("Retry-After");
    const seconds = /^\d+$/.test(retryAfter || "") ? ` in ${retryAfter} seconds` : "";
    if (retryAfter && /^\d+$/.test(retryAfter)) {
      return new Error(`Too many requests. Retry in ${retryAfter} seconds.`);
    }
    return new Error(body?.detail || "Too many requests. Retry later.");
  }

  return new Error(body?.detail || `Request failed with status ${response.status}`);
}
