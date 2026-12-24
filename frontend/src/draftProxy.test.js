// @vitest-environment node
import { createServer as createHttpServer } from "node:http";
import { createServer as createViteServer } from "vite";
import { expect, it } from "vitest";
import config from "../vite.config.js";

it("proxies public team resolution to the API", async () => {
  const backend = createHttpServer((request, response) => {
    response.writeHead(200, { "content-type": "application/json" });
    response.end(JSON.stringify({ url: request.url }));
  });
  await new Promise((resolve) => backend.listen(0, "127.0.0.1", resolve));
  const target = `http://127.0.0.1:${backend.address().port}`;
  const proxy = Object.fromEntries(
    Object.keys(config.server.proxy).map((path) => [path, target])
  );
  const vite = await createViteServer({
    configFile: false,
    logLevel: "silent",
    server: { host: "127.0.0.1", port: 0, proxy },
  });

  try {
    await vite.listen();
    const response = await fetch(
      `http://127.0.0.1:${vite.httpServer.address().port}/draft/resolve?entry_id=299995`
    );
    expect(response.headers.get("content-type")).toContain("application/json");
    expect(await response.json()).toEqual({ url: "/draft/resolve?entry_id=299995" });
  } finally {
    await vite.close();
    await new Promise((resolve, reject) => backend.close((error) => error ? reject(error) : resolve()));
  }
});
