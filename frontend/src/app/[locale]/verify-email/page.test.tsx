/**
 * Email verification page: the salon comes from the host (docs/DECISIONS.md
 * § Frontend › "Routing and hosts", decided 11.12.2026), never from a
 * client-sent `x-salon-slug`. The status component's behaviour is covered by
 * VerifyEmailStatus.test.tsx, so it is replaced here by a stub that shows
 * the slug it gets.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

vi.mock("./VerifyEmailStatus", () => ({
  default: ({ slug }: { slug: string }) => <p>{`verify-component for ${slug}`}</p>,
}));

import { headers } from "next/headers";

import { requestHeaders, SALON_HOST } from "@/testing/requestHeaders";

import VerifyEmailPage from "./page";

describe("VerifyEmailPage", () => {
  it("test_the_salon_comes_from_the_host_not_a_client_header", async () => {
    vi.mocked(headers).mockResolvedValueOnce(
      requestHeaders({ host: SALON_HOST, "x-salon-slug": "other-salon" }),
    );

    const html = renderToStaticMarkup(await VerifyEmailPage());

    expect(html).toContain("verify-component for bella-demo");
  });
});
