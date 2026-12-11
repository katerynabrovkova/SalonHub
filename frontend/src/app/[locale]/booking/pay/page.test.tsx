/**
 * `/booking/pay` renders the token-moving inline script in its server HTML
 * (docs/DECISIONS.md "Booking > Guest token", decided 11.11.2026).
 */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

vi.mock("./PaymentStatus", () => ({
  default: ({ slug }: { slug: string }) => <p>{`pay-component for ${slug}`}</p>,
}));

import { headers } from "next/headers";

import { buildFragmentTokenScript, PAY_TOKEN_SCRIPT_CONFIG } from "@/lib/security/fragmentTokenScript";
import { pageRequestHeaders, requestHeaders, SALON_HOST } from "@/testing/requestHeaders";

import BookingPayPage from "./page";

const mockedHeaders = vi.mocked(headers);

describe("booking pay page script", () => {
  // docs/DECISIONS.md § Frontend › "Routing and hosts" (decided 11.12.2026).
  it("test_the_salon_comes_from_the_host_not_a_client_header", async () => {
    mockedHeaders.mockResolvedValueOnce(
      requestHeaders({ host: SALON_HOST, "x-salon-slug": "other-salon" }),
    );

    const html = renderToStaticMarkup(await BookingPayPage());

    expect(html).toContain("pay-component for bella-demo");
  });

  it("test_server_html_contains_the_pay_script_before_the_component", async () => {
    mockedHeaders.mockResolvedValueOnce(pageRequestHeaders("bella-demo"));

    const html = renderToStaticMarkup(await BookingPayPage());

    const expected = buildFragmentTokenScript(PAY_TOKEN_SCRIPT_CONFIG);
    expect(expected).not.toBe("");
    const scriptAt = html.indexOf(`<script>${expected}</script>`);
    expect(scriptAt).toBeGreaterThanOrEqual(0);
    expect(scriptAt).toBeLessThan(html.indexOf("pay-component"));
  });
});
