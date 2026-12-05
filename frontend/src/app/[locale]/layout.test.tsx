import { useLocale } from "next-intl";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SUPPORTED_LANGUAGES } from "@/lib/i18n/languages";

// docs/DECISIONS.md § Frontend › "Site language": <html lang> is the language
// of the page address (the [locale] segment the proxy accepted), and every
// page gets next-intl's provider in that language.
//
// Rendered to static markup in the node environment, not with Testing
// Library: render() mounts into a <div>, where an <html> element is invalid
// nesting. Everything the layout renders around `children` is mocked.

vi.mock("next/font/google", () => ({
  Geist: () => ({ variable: "font-sans" }),
  Geist_Mono: () => ({ variable: "font-mono" }),
}));

// The request's `site_theme` cookie (docs/DECISIONS.md § Frontend › "Design
// system"); none unless a test sets it.
const request = vi.hoisted(() => ({ themeCookie: undefined as string | undefined }));
vi.mock("next/headers", () => ({
  cookies: vi.fn(async () => ({
    get: (name: string) =>
      name === "site_theme" && request.themeCookie !== undefined
        ? { name, value: request.themeCookie }
        : undefined,
  })),
}));

beforeEach(() => {
  request.themeCookie = undefined;
});

vi.mock("../AssistantWidgetLoader", () => ({ default: () => null }));
vi.mock("../NavigationProgress", () => ({ default: () => null }));
vi.mock("../AuthContext", () => ({
  AuthProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}));

import RootLayout from "./layout";

function ShowLocale() {
  return <p>locale={useLocale()}</p>;
}

async function renderLayout(locale: string, children: ReactNode = <main>page</main>) {
  const element = await RootLayout({
    children,
    params: Promise.resolve({ locale }),
  } as unknown as LayoutProps<"/[locale]">);
  return renderToStaticMarkup(element);
}

describe("RootLayout", () => {
  it.each(SUPPORTED_LANGUAGES)("test_html_lang_is_the_address_language_(%s)", async (language) => {
    expect(await renderLayout(language)).toMatch(new RegExp(`^<html[^>]*\\slang="${language}"`));
  });

  it.each(["de", "EN", "favicon.ico"])(
    "test_a_segment_that_is_not_a_platform_language_is_a_404_(%s)",
    async (segment) => {
      await expect(renderLayout(segment)).rejects.toMatchObject({
        digest: expect.stringContaining("404"),
      });
    },
  );

  it("test_pages_get_the_intl_provider_in_the_address_language", async () => {
    expect(await renderLayout("ka", <ShowLocale />)).toContain("locale=ka");
  });

  // The visitor's theme choice reaches <html> from the server, so the first
  // paint already has it; without a valid choice there is no attribute and
  // the device setting applies (in CSS).
  it.each(["light", "dark"])("test_html_data_theme_is_the_site_theme_cookie_(%s)", async (theme) => {
    request.themeCookie = theme;

    expect(await renderLayout("uk")).toMatch(new RegExp(`^<html[^>]*\\sdata-theme="${theme}"`));
  });

  it("test_no_site_theme_cookie_renders_no_data_theme", async () => {
    expect(await renderLayout("uk")).not.toMatch(/^<html[^>]*\sdata-theme=/);
  });

  it.each(["auto", "Dark"])("test_an_invalid_site_theme_renders_no_data_theme_(%s)", async (value) => {
    request.themeCookie = value;

    expect(await renderLayout("uk")).not.toMatch(/^<html[^>]*\sdata-theme=/);
  });

  it("test_an_injected_site_theme_renders_no_data_theme_and_never_reaches_the_markup", async () => {
    const value = '"><script>';
    request.themeCookie = value;

    const markup = await renderLayout("uk");
    expect(markup).not.toMatch(/^<html[^>]*\sdata-theme=/);
    expect(markup).not.toContain(value);
  });
});
