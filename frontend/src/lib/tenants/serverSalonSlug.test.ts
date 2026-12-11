/**
 * The salon slug on the server (docs/DECISIONS.md § Frontend › "Routing and
 * hosts", decided 11.12.2026): read from `Host` through one helper with the
 * same `resolveSlugFromHost` the proxy uses; never from `x-salon-slug` or
 * `X-Forwarded-Host`. Before each test the module registry is reset and the
 * `next/headers` mock cleared, and each test imports the module and the mock
 * afresh, so no test depends on another or on their order (and a module that
 * reads the platform domain on load sees the test's own env).
 */
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { APEX_HOST, requestHeaders, SALON_HOST } from "@/testing/requestHeaders";

vi.mock("next/headers", () => ({
  headers: vi.fn(),
}));

vi.mock("@/lib/tenants/getSalonSite", () => ({
  getSalonSite: vi.fn(),
}));

/** The `next/headers` mock the freshly loaded modules see. */
async function headersMock() {
  return vi.mocked((await import("next/headers")).headers);
}

async function serverSalonSlug(values: Record<string, string>): Promise<string | null> {
  (await headersMock()).mockResolvedValue(requestHeaders(values));
  const { getServerSalonSlug } = await import("./serverSalonSlug");
  return getServerSalonSlug();
}

beforeEach(async () => {
  vi.resetModules();
  (await headersMock()).mockReset();
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("getServerSalonSlug", () => {
  it("test_a_salon_host_gives_its_slug", async () => {
    expect(await serverSalonSlug({ host: SALON_HOST })).toBe("bella-demo");
  });

  it("test_the_apex_gives_null", async () => {
    expect(await serverSalonSlug({ host: APEX_HOST })).toBeNull();
  });

  it("test_a_client_salon_header_is_ignored_on_a_salon_host", async () => {
    expect(await serverSalonSlug({ host: SALON_HOST, "x-salon-slug": "other-salon" })).toBe(
      "bella-demo",
    );
  });

  it("test_a_client_salon_header_is_ignored_on_the_apex", async () => {
    expect(await serverSalonSlug({ host: APEX_HOST, "x-salon-slug": "bella-demo" })).toBeNull();
  });

  it("test_x_forwarded_host_is_ignored", async () => {
    expect(
      await serverSalonSlug({ host: APEX_HOST, "x-forwarded-host": SALON_HOST }),
    ).toBeNull();
    expect(
      await serverSalonSlug({
        host: SALON_HOST,
        "x-forwarded-host": "other-salon.localhost:3000",
      }),
    ).toBe("bella-demo");
  });

  it("test_a_missing_host_gives_null", async () => {
    expect(await serverSalonSlug({})).toBeNull();
  });

  it("test_the_proxy_and_the_helper_agree_for_the_same_platform_domain", async () => {
    // Both read the platform domain when their module loads, which happens
    // below, after the env is set (the registry was reset in beforeEach).
    vi.stubEnv("NEXT_PUBLIC_PLATFORM_DOMAIN", "example.test");
    const { getServerSalonSlug } = await import("./serverSalonSlug");
    const { proxy } = await import("@/proxy");
    const freshHeaders = await headersMock();
    const mockedGetSalonSite = vi.mocked((await import("@/lib/tenants/getSalonSite")).getSalonSite);

    for (const host of [
      "bella.example.test",
      "example.test",
      "www.example.test",
      "BELLA.example.test",
      "bella-demo.localhost:3000",
      "bella.salonhub.com",
      "10.0.0.1",
    ]) {
      mockedGetSalonSite.mockReset();
      mockedGetSalonSite.mockResolvedValue(null);
      await proxy(new NextRequest(`http://${host}/uk/services`, { headers: { host } }));
      // The proxy's slug is the one it fetches the salon's site for.
      const proxySlug = mockedGetSalonSite.mock.calls[0]?.[0] ?? null;

      freshHeaders.mockResolvedValue(requestHeaders({ host }));
      expect({ host, slug: await getServerSalonSlug() }).toEqual({ host, slug: proxySlug });
    }
    // The cases above must cover both answers, or agreement proves little.
    freshHeaders.mockResolvedValue(requestHeaders({ host: "bella.example.test" }));
    expect(await getServerSalonSlug()).toBe("bella");
  });
});
