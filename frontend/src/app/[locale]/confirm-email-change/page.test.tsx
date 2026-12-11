// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

// The page only resolves the slug and renders the status component
// (docs/DECISIONS.md § "Item 8 decisions (change email)"); the component's
// behaviour is covered by ConfirmEmailChangeStatus.test.tsx, so it is
// replaced here by a spy.
vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

const renderedProps: { slug: string }[] = [];
vi.mock("./ConfirmEmailChangeStatus", () => ({
  default: (props: { slug: string }) => {
    renderedProps.push(props);
    return null;
  },
}));

// Imported after the mocks above so the mocked modules are what page.tsx sees.
import { pageRequestHeaders, requestHeaders, SALON_HOST } from "@/testing/requestHeaders";
import { headers } from "next/headers";

import ConfirmEmailChangePage from "./page";

const mockedHeaders = vi.mocked(headers);

describe("ConfirmEmailChangePage", () => {
  // docs/DECISIONS.md § Frontend › "Routing and hosts" (decided 11.12.2026).
  it("test_the_salon_comes_from_the_host_not_a_client_header", async () => {
    mockedHeaders.mockResolvedValueOnce(
      requestHeaders({ host: SALON_HOST, "x-salon-slug": "other-salon" }),
    );

    render(await ConfirmEmailChangePage());

    expect(renderedProps.at(-1)).toEqual({ slug: "bella-demo" });
  });

  it("test_renders_status_component_with_slug_from_header", async () => {
    mockedHeaders.mockResolvedValueOnce(pageRequestHeaders("bella-demo"));

    render(await ConfirmEmailChangePage());

    expect(renderedProps.at(-1)).toEqual({ slug: "bella-demo" });
  });
});
