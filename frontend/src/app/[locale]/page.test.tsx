/**
 * Home page: the salon comes from the host (docs/DECISIONS.md § Frontend ›
 * "Routing and hosts", decided 11.12.2026), so a client-sent `x-salon-slug`
 * on the apex still shows the platform placeholder.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

import { headers } from "next/headers";

import { APEX_HOST, requestHeaders } from "@/testing/requestHeaders";

import Home from "./page";

describe("Home", () => {
  it("test_a_client_salon_header_on_the_apex_shows_the_platform_placeholder", async () => {
    vi.mocked(headers).mockResolvedValueOnce(
      requestHeaders({ host: APEX_HOST, "x-salon-slug": "bella-demo" }),
    );

    const html = renderToStaticMarkup(await Home());

    expect(html).toContain("Платформа ще в розробці.");
  });
});
