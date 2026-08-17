const test = require("node:test");
const assert = require("node:assert/strict");
const { readBackendJsonResponse } = require("./backend-response.js");

function response({ ok, status, body, statusText = "" }) {
  return {
    ok,
    status,
    statusText,
    text: async () => body,
  };
}

test("returns parsed JSON for a successful picker response", async () => {
  const result = await readBackendJsonResponse(response({
    ok: true,
    status: 200,
    body: '{"items":[{"id":"entity-1","name":"Example Ltd"}]}',
  }));
  assert.deepEqual(result.items, [{ id: "entity-1", name: "Example Ltd" }]);
});

test("surfaces a useful backend error when failure is not JSON", async () => {
  await assert.rejects(
    readBackendJsonResponse(response({
      ok: false,
      status: 500,
      statusText: "Internal Server Error",
      body: "Internal Server Error",
    })),
    /Backend returned HTTP 500: Internal Server Error/,
  );
});
