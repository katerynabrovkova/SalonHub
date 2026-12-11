/**
 * Reviews page: the salon comes from the host (docs/DECISIONS.md § Frontend ›
 * "Routing and hosts", decided 11.12.2026), never from a client-sent
 * `x-salon-slug`.
 */
import { describe, expect, it, vi } from "vitest";

vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

// Mock the data-fetch module boundary, same convention as the other page
// tests.
vi.mock("@/lib/reviews/getReviews", () => ({
  getReviews: vi.fn(),
}));

import { headers } from "next/headers";

import { getReviews } from "@/lib/reviews/getReviews";
import { requestHeaders, SALON_HOST } from "@/testing/requestHeaders";

import ReviewsPage from "./page";

describe("ReviewsPage", () => {
  it("test_the_salon_comes_from_the_host_not_a_client_header", async () => {
    vi.mocked(headers).mockResolvedValueOnce(
      requestHeaders({ host: SALON_HOST, "x-salon-slug": "other-salon" }),
    );
    vi.mocked(getReviews).mockResolvedValueOnce([]);

    await ReviewsPage();

    expect(vi.mocked(getReviews).mock.calls[0]?.[0]).toBe("bella-demo");
  });
});
