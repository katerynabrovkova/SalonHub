/**
 * Guest manage page id (docs/DECISIONS.md § Frontend › "Site language", "How
 * the proxy answers", decided 06.12.2026): the id accepts only digits,
 * anything else is a 404, even a value Number() reads as an integer.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

// notFound() throws in real Next.js to halt rendering; the mock throws too,
// same convention as specialists/[id]/page.test.tsx.
vi.mock("next/navigation", () => ({
  notFound: vi.fn(() => {
    throw new Error("NEXT_NOT_FOUND");
  }),
}));

vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

vi.mock("./ManageAppointment", () => ({
  default: ({ appointmentId, slug }: { appointmentId: number; slug: string }) => (
    <p>{`manage-component ${appointmentId} for ${slug}`}</p>
  ),
}));

import { headers } from "next/headers";

import { pageRequestHeaders, requestHeaders, SALON_HOST } from "@/testing/requestHeaders";

import ManageAppointmentPage from "./page";

const mockedHeaders = vi.mocked(headers);

beforeEach(() => {
  mockedHeaders.mockReset();
});

function withSlug() {
  mockedHeaders.mockResolvedValueOnce(pageRequestHeaders("bella-demo"));
}

describe("guest manage page id", () => {
  // docs/DECISIONS.md § Frontend › "Routing and hosts" (decided 11.12.2026).
  it("test_the_salon_comes_from_the_host_not_a_client_header", async () => {
    mockedHeaders.mockResolvedValueOnce(
      requestHeaders({ host: SALON_HOST, "x-salon-slug": "other-salon" }),
    );

    const html = renderToStaticMarkup(
      await ManageAppointmentPage({ params: Promise.resolve({ id: "5" }) }),
    );

    expect(html).toContain("manage-component 5 for bella-demo");
  });

  it("test_plain_integer_id_renders_the_manage_component_for_that_id", async () => {
    withSlug();

    const html = renderToStaticMarkup(
      await ManageAppointmentPage({ params: Promise.resolve({ id: "5" }) }),
    );

    expect(html).toContain("manage-component 5");
  });

  it.each(["1.0", "1e0", "-1", "+1", " 1", "", " "])(
    "test_non_digit_id_calls_not_found_(%j)",
    async (id) => {
      withSlug();

      await expect(ManageAppointmentPage({ params: Promise.resolve({ id }) })).rejects.toThrow(
        "NEXT_NOT_FOUND",
      );
    },
  );
});
