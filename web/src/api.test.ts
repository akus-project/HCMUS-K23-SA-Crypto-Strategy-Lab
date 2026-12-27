import { describe, expect, it } from "vitest";

import { readJson } from "./api";

describe("readJson error formatting", () => {
  it("extracts string detail", async () => {
    const res = new Response(JSON.stringify({ detail: "invalid date range" }), {
      status: 400,
      statusText: "Bad Request",
    });
    await expect(readJson(res)).rejects.toThrow("invalid date range");
  });

  it("formats FastAPI 422 validation error arrays with field names", async () => {
    const res = new Response(
      JSON.stringify({
        detail: [
          {
            loc: ["body", "strategy_definition_id"],
            msg: "Field required",
            type: "missing",
          },
          {
            loc: ["body", "strategy_version"],
            msg: "Field required",
            type: "missing",
          },
        ],
      }),
      { status: 422, statusText: "Unprocessable Content" },
    );
    await expect(readJson(res)).rejects.toThrow(
      "strategy_definition_id: Field required; strategy_version: Field required",
    );
  });

  it("extracts message or code from object detail", async () => {
    const res = new Response(
      JSON.stringify({
        detail: { code: "trace_unavailable", message: "No trace data" },
      }),
      { status: 404, statusText: "Not Found" },
    );
    await expect(readJson(res)).rejects.toThrow("No trace data");
  });
});
