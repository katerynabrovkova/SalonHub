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

// next/font/google is a build-time transform; each loader returns its
// variable class as `variable-<loader>`. The 10 fonts of docs/DECISIONS.md §
// Frontend › "Design system" (Fonts bullets) are declared in src/app/fonts.ts.
const FONT_LOADERS = vi.hoisted(() => [
  "Golos_Text",
  "Noto_Sans_Georgian",
  "Yeseva_One",
  "Playfair_Display",
  "Cormorant_Garamond",
  "Prata",
  "Lora",
  "Forum",
  "Montserrat",
  "Raleway",
]);
vi.mock("next/font/google", () => ({
  ...Object.fromEntries(
    FONT_LOADERS.map((loader) => [
      loader,
      () => ({ className: `class-${loader}`, variable: `variable-${loader}` }),
    ]),
  ),
}));

// The request's `site_theme` cookie and the proxy's salon look headers
// (docs/DECISIONS.md § Frontend › "Design system"); none unless a test sets
// them.
const request = vi.hoisted(() => ({
  themeCookie: undefined as string | undefined,
  headers: {} as Record<string, string>,
}));
vi.mock("next/headers", () => ({
  cookies: vi.fn(async () => ({
    get: (name: string) =>
      name === "site_theme" && request.themeCookie !== undefined
        ? { name, value: request.themeCookie }
        : undefined,
  })),
  headers: vi.fn(async () => new Headers(request.headers)),
}));

beforeEach(() => {
  request.themeCookie = undefined;
  request.headers = {};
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

  // The salon's look reaches <html> from the proxy's request headers. The
  // layout checks them against the allowlists again and always renders all
  // three attributes; a missing or unknown value renders that field's default
  // (bordo-cream, round, yeseva-one).
  it("test_html_gets_the_salon_look_from_the_proxy_headers", async () => {
    request.headers = {
      "x-salon-palette": "olive-linen",
      "x-salon-button-shape": "soft",
      "x-salon-heading-font": "lora",
    };

    const markup = await renderLayout("uk");

    expect(markup).toMatch(/^<html[^>]*\sdata-palette="olive-linen"/);
    expect(markup).toMatch(/^<html[^>]*\sdata-button-shape="soft"/);
    expect(markup).toMatch(/^<html[^>]*\sdata-heading-font="lora"/);
  });

  it("test_without_look_headers_html_gets_the_default_look", async () => {
    const markup = await renderLayout("uk");

    expect(markup).toMatch(/^<html[^>]*\sdata-palette="bordo-cream"/);
    expect(markup).toMatch(/^<html[^>]*\sdata-button-shape="round"/);
    expect(markup).toMatch(/^<html[^>]*\sdata-heading-font="yeseva-one"/);
  });

  it.each([
    {
      name: "palette",
      header: "x-salon-palette",
      bad: "red",
      attribute: "data-palette",
      fallback: "bordo-cream",
    },
    {
      name: "button_shape",
      header: "x-salon-button-shape",
      bad: "square",
      attribute: "data-button-shape",
      fallback: "round",
    },
    {
      name: "heading_font",
      header: "x-salon-heading-font",
      bad: "Lora",
      attribute: "data-heading-font",
      fallback: "yeseva-one",
    },
  ])(
    "test_an_unknown_look_value_renders_that_default_($name)",
    async ({ header, bad, attribute, fallback }) => {
      request.headers = {
        "x-salon-palette": "olive-linen",
        "x-salon-button-shape": "soft",
        "x-salon-heading-font": "lora",
        [header]: bad,
      };

      const markup = await renderLayout("uk");

      expect(markup).toMatch(new RegExp(`^<html[^>]*\\s${attribute}="${fallback}"`));
      expect(markup).not.toMatch(new RegExp(`^<html[^>]*\\s${attribute}="${bad}"`));
      // The other two keep the salon's values.
      const others = {
        "data-palette": "olive-linen",
        "data-button-shape": "soft",
        "data-heading-font": "lora",
      };
      for (const [other, value] of Object.entries(others)) {
        if (other !== attribute) {
          expect(markup).toMatch(new RegExp(`^<html[^>]*\\s${other}="${value}"`));
        }
      }
    },
  );

  // Every font's CSS variable is defined on <html>, so the data-heading-font
  // and :lang(ka) rules in globals.css can pick from all of them; the
  // browser downloads only the files the rendered text uses.
  it("test_html_class_has_every_font_variable", async () => {
    const htmlClass = /^<html[^>]*\sclass="([^"]*)"/.exec(await renderLayout("uk"))?.[1] ?? "";

    const classes = htmlClass.split(/\s+/);
    for (const loader of FONT_LOADERS) {
      expect(classes, loader).toContain(`variable-${loader}`);
    }
  });

  it("test_an_injected_look_value_renders_the_defaults_and_never_reaches_the_markup", async () => {
    const value = '"><script>';
    request.headers = {
      "x-salon-palette": value,
      "x-salon-button-shape": value,
      "x-salon-heading-font": value,
    };

    const markup = await renderLayout("uk");

    expect(markup).toMatch(/^<html[^>]*\sdata-palette="bordo-cream"/);
    expect(markup).toMatch(/^<html[^>]*\sdata-button-shape="round"/);
    expect(markup).toMatch(/^<html[^>]*\sdata-heading-font="yeseva-one"/);
    expect(markup).not.toContain(value);
  });
});
