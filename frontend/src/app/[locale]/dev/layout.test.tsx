import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// docs/DECISIONS.md § Frontend › "Design system", Verification: the layout
// gate for /dev fails closed. Only NODE_ENV `development` opens it; anything
// else, including an unset or unknown value, is a 404.

// notFound() throws in real Next.js to halt rendering; the mock throws too.
vi.mock("next/navigation", () => ({
  notFound: vi.fn(() => {
    throw new Error("NEXT_NOT_FOUND");
  }),
}));

import { notFound } from "next/navigation";

import DevLayout from "./layout";

const render = () => renderToStaticMarkup(<DevLayout>{<p data-child="">page</p>}</DevLayout>);

beforeEach(() => {
  vi.mocked(notFound).mockClear();
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("the /dev layout gate", () => {
  it("test_development_renders_the_page", () => {
    vi.stubEnv("NODE_ENV", "development");

    expect(render()).toContain("data-child");
    expect(notFound).not.toHaveBeenCalled();
  });

  it.each([
    { name: "production", value: "production" },
    { name: "test", value: "test" },
    { name: "unknown", value: "staging" },
    { name: "capitalised", value: "Development" },
    { name: "empty", value: "" },
  ])("test_any_other_environment_gives_not_found_($name)", ({ value }) => {
    vi.stubEnv("NODE_ENV", value);

    expect(render).toThrow("NEXT_NOT_FOUND");
    expect(notFound).toHaveBeenCalledTimes(1);
  });

  it("test_an_unset_environment_gives_not_found", () => {
    vi.stubEnv("NODE_ENV", undefined);

    expect(render).toThrow("NEXT_NOT_FOUND");
    expect(notFound).toHaveBeenCalledTimes(1);
  });
});
