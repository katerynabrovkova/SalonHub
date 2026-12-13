import { describe, expect, it } from "vitest";

import {
  type Category,
  compareWithExceptions,
  type Finding,
  scanCss,
  scanSource,
} from "@/testing/scanHardcodedValues";

// docs/DECISIONS.md § Frontend › "Design system", Verification: what the
// "no hardcoded colours or arbitrary sizes in the frontend source" test
// counts, what it never counts, and how it compares the tree with the
// exception list.

/** The findings of a TSX snippet as [category, token] pairs, in source order. */
const found = (source: string): [Category, string][] =>
  scanSource(source, "Example.tsx").map(({ category, token }) => [category, token]);

const foundInCss = (source: string): [Category, string][] =>
  scanCss(source).map(({ category, token }) => [category, token]);

const finding = (category: Category, line: number, token: string): Finding => ({
  category,
  line,
  token,
  hint: `hint for ${token}`,
});

describe("scanSource: what counts", () => {
  // P1
  it("test_palette_colours_count_with_variants_and_opacity", () => {
    expect(
      found(
        `<div className="bg-zinc-100 dark:hover:bg-zinc-500/50 text-white backdrop:bg-black/40 border-taupe-200" />`,
      ),
    ).toEqual([
      ["palette-colour", "bg-zinc-100"],
      ["palette-colour", "dark:hover:bg-zinc-500/50"],
      ["palette-colour", "text-white"],
      ["palette-colour", "backdrop:bg-black/40"],
      ["palette-colour", "border-taupe-200"],
    ]);
  });

  // P2
  it("test_hex_literals_count_in_constants_style_objects_and_attributes", () => {
    expect(
      found(
        [
          `const ACCENT = "#4A0F18";`,
          `const el = <svg style={{ color: "#fff" }} fill="#000" stroke="#FFFFFF80" />;`,
        ].join("\n"),
      ),
    ).toEqual([
      ["colour-literal", "#4A0F18"],
      ["colour-literal", "#fff"],
      ["colour-literal", "#000"],
      ["colour-literal", "#FFFFFF80"],
    ]);
  });

  // P3
  it("test_rgb_hsl_oklch_lab_and_hwb_colours_count", () => {
    expect(
      found(
        [
          `const a = "rgb(0 0 0)";`,
          `const b = "rgba(0, 0, 0, 0.5)";`,
          `const c = "hsl(10 20% 30%)";`,
          `const d = "oklch(0.5 0.1 20)";`,
          `const e = "lab(50% 40 59)";`,
          `const f = "hwb(12 50% 0%)";`,
        ].join("\n"),
      ),
    ).toEqual([
      ["colour-literal", "rgb(0 0 0)"],
      ["colour-literal", "rgba(0, 0, 0, 0.5)"],
      ["colour-literal", "hsl(10 20% 30%)"],
      ["colour-literal", "oklch(0.5 0.1 20)"],
      ["colour-literal", "lab(50% 40 59)"],
      ["colour-literal", "hwb(12 50% 0%)"],
    ]);
  });

  // P4
  it("test_tailwind_default_text_sizes_count_with_variants_and_line_height", () => {
    expect(found(`<p className="text-sm lg:text-xl text-sm/6 hover:text-base text-9xl" />`)).toEqual([
      ["text-size", "text-sm"],
      ["text-size", "lg:text-xl"],
      ["text-size", "text-sm/6"],
      ["text-size", "hover:text-base"],
      ["text-size", "text-9xl"],
    ]);
  });

  // P5
  it("test_tailwind_default_radii_count_bare_side_and_sized", () => {
    expect(
      found(
        `<div className="rounded rounded-l rounded-tl-lg hover:rounded-md rounded-4xl rounded-ee-sm" />`,
      ),
    ).toEqual([
      ["radius", "rounded"],
      ["radius", "rounded-l"],
      ["radius", "rounded-tl-lg"],
      ["radius", "hover:rounded-md"],
      ["radius", "rounded-4xl"],
      ["radius", "rounded-ee-sm"],
    ]);
  });

  // P6
  it("test_arbitrary_values_count_once_each", () => {
    expect(
      found(
        `<div className="w-[440px] text-[11px] bg-[#fff] [mask-type:luminance] lg:max-w-[85%]" />`,
      ),
    ).toEqual([
      ["arbitrary", "w-[440px]"],
      ["arbitrary", "text-[11px]"],
      ["arbitrary", "bg-[#fff]"],
      ["arbitrary", "[mask-type:luminance]"],
      ["arbitrary", "lg:max-w-[85%]"],
    ]);
  });

  // P7
  it("test_spacing_outside_the_allowed_steps_counts", () => {
    expect(found(`<div className="p-5 gap-0.5 -mt-10 space-y-5 p-px md:px-5" />`)).toEqual([
      ["spacing", "p-5"],
      ["spacing", "gap-0.5"],
      ["spacing", "-mt-10"],
      ["spacing", "space-y-5"],
      ["spacing", "p-px"],
      ["spacing", "md:px-5"],
    ]);
  });

  // P8
  it("test_classes_in_template_literals_and_helpers_count", () => {
    expect(
      found(
        [
          `const BASE = "flex bg-zinc-900";`,
          `const TONE = { warn: "text-amber-700" };`,
          `const shape = (on: boolean) => (on ? "rounded-lg" : "rounded-card");`,
          "const el = <div className={`${BASE} text-sm ${shape(true)}`} />;",
        ].join("\n"),
      ),
    ).toEqual([
      ["palette-colour", "bg-zinc-900"],
      ["palette-colour", "text-amber-700"],
      ["radius", "rounded-lg"],
      ["text-size", "text-sm"],
    ]);
  });

  // P9
  it("test_findings_carry_their_line_and_token", () => {
    const source = ["const a = 1;", "", `const el = <p className="flex text-sm" />;`].join("\n");
    expect(scanSource(source, "Example.tsx")).toEqual([
      expect.objectContaining({ category: "text-size", line: 3, token: "text-sm" }),
    ]);
  });

  // P10
  it("test_each_finding_names_the_token_to_use_instead", () => {
    const hintFor = (className: string): string =>
      scanSource(`<div className="${className}" />`, "Example.tsx")[0]?.hint ?? "";
    expect(hintFor("text-sm")).toMatch(/text-secondary/);
    expect(hintFor("bg-zinc-900")).toMatch(/bg-card/);
    expect(hintFor("rounded-lg")).toMatch(/rounded-control/);
    expect(hintFor("px-5")).toMatch(/px-4.*px-6/);
    expect(hintFor("w-[440px]")).toMatch(/globals\.css/);
  });

  // P12
  it("test_px_values_in_inline_style_objects_count", () => {
    expect(
      found(
        "const el = <div style={{ width: 440, marginTop: \"12px\", opacity: 0.5, zIndex: 2, animationDelay: `${d}ms` }} />;",
      ),
    ).toEqual([
      ["inline-px", "width: 440"],
      ["inline-px", 'marginTop: "12px"'],
    ]);
  });

  // P13
  it("test_font_family_in_inline_style_objects_counts", () => {
    expect(
      found(
        [
          `const a = <p style={{ fontFamily: "Arial, sans-serif" }} />;`,
          `const b = <p style={{ fontFamily: "var(--font-prata)" }} />;`,
        ].join("\n"),
      ),
    ).toEqual([
      ["inline-font-family", 'fontFamily: "Arial, sans-serif"'],
      ["inline-font-family", 'fontFamily: "var(--font-prata)"'],
    ]);
  });

  // P14
  it("test_tailwind_default_shadows_and_blurs_count", () => {
    expect(
      found(
        `<div className="shadow shadow-lg hover:shadow-md drop-shadow-sm blur-sm backdrop-blur inset-shadow-xs text-shadow-lg" />`,
      ),
    ).toEqual([
      ["shadow-blur", "shadow"],
      ["shadow-blur", "shadow-lg"],
      ["shadow-blur", "hover:shadow-md"],
      ["shadow-blur", "drop-shadow-sm"],
      ["shadow-blur", "blur-sm"],
      ["shadow-blur", "backdrop-blur"],
      ["shadow-blur", "inset-shadow-xs"],
      ["shadow-blur", "text-shadow-lg"],
    ]);
  });

  // The elevation and glass levels (docs/design/components.md § "Elevation
  // and glass tokens") are the tokens to use instead.
  it("test_shadow_and_blur_hints_name_the_elevation_and_glass_tokens", () => {
    const hintFor = (className: string): string =>
      scanSource(`<div className="${className}" />`, "Example.tsx")[0]?.hint ?? "";
    for (const className of ["shadow-lg", "backdrop-blur-md"]) {
      const hint = hintFor(className);
      expect(hint, className).not.toMatch(/no shadow or blur token yet/);
      for (const token of [
        "shadow-soft",
        "shadow-float",
        "shadow-menu",
        "shadow-window",
        "glass-window",
        "glass-float",
        "overlay",
      ]) {
        expect(hint, `${className} names ${token}`).toMatch(new RegExp(`\\b${token}\\b`));
      }
    }
  });

  // P15
  it("test_class_fragments_ending_in_a_utility_prefix_count_but_ids_do_not", () => {
    expect(
      found(
        "const el = <p className={`text-${size} font-medium`} id={`profile-${field}`} aria-describedby={`${id}-hint`} />;",
      ),
    ).toEqual([["dynamic-class", "text-"]]);
  });
});

describe("scanSource: gap-x and gap-y", () => {
  it("test_gap_x_and_gap_y_use_the_allowed_steps_and_get_a_real_hint", () => {
    const findings = scanSource(`<div className="gap-x-4 gap-y-4 gap-x-5" />`, "Example.tsx");
    expect(findings.map(({ category, token }) => [category, token])).toEqual([
      ["spacing", "gap-x-5"],
    ]);
    expect(findings[0]?.hint).toMatch(/gap-x-4 or gap-x-6/);
  });
});

describe("scanCss: @apply", () => {
  it("test_apply_class_lists_count_like_classes_in_strings", () => {
    expect(
      foundInCss(".btn { @apply bg-zinc-900 text-sm rounded-card p-4 px-5; color: var(--x); }"),
    ).toEqual([
      ["palette-colour", "bg-zinc-900"],
      ["text-size", "text-sm"],
      ["spacing", "px-5"],
    ]);
  });
});

describe("scanCss: the last declaration of a block", () => {
  it("test_a_declaration_without_a_final_semicolon_counts", () => {
    expect(foundInCss(".a { color: #fff }")).toEqual([["colour-literal", "#fff"]]);
  });
});

describe("scanCss: what counts", () => {
  // P11
  it("test_colour_literals_and_lengths_in_ordinary_declarations_count", () => {
    expect(
      foundInCss(".a { padding-right: 440px; color: #fff; background: rgb(0 0 0); margin: 1rem; }"),
    ).toEqual([
      ["css-length", "440px"],
      ["colour-literal", "#fff"],
      ["colour-literal", "rgb(0 0 0)"],
      ["css-length", "1rem"],
    ]);
  });
});

describe("scanSource and scanCss: what never counts", () => {
  // N1
  it("test_colour_roles_and_keywords_are_not_flagged", () => {
    expect(
      found(
        `<div className="bg-bg bg-card bg-raised text-ink text-muted border-line bg-accent text-accent-text text-on-accent text-error text-success bg-transparent text-current" />`,
      ),
    ).toEqual([]);
  });

  // N2
  it("test_role_text_sizes_radii_and_alignment_are_not_flagged", () => {
    expect(
      found(
        `<div className="text-title text-body text-button-small text-input text-left text-center rounded-control rounded-card rounded-window rounded-sheet rounded-button rounded-full rounded-t-card" />`,
      ),
    ).toEqual([]);
  });

  // N3
  it("test_allowed_spacing_steps_keywords_and_sizes_are_not_flagged", () => {
    expect(
      found(
        `<div className="p-1 p-2 p-3 p-4 p-6 p-8 p-12 gap-12 mx-auto h-header pt-header -mt-2 space-y-4 w-10 h-11 size-5 inset-0 top-1/2" />`,
      ),
    ).toEqual([]);
  });

  // N4
  it("test_comments_are_not_scanned", () => {
    expect(
      found(
        [
          "// bg-zinc-500 text-sm #fff",
          "/* rounded-lg w-[440px] */",
          "const el = <div>{/* shadow-lg */}</div>;",
        ].join("\n"),
      ),
    ).toEqual([]);
  });

  // N5
  it("test_selectors_paths_ids_and_arbitrary_variants_are_not_flagged", () => {
    expect(
      found(
        [
          `import page from "@/app/[locale]/page";`,
          `const SELECTOR = 'button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])';`,
          `const MATCHER = "/((?!_next|\\\\.well-known/|[^/]*\\\\.[^/]*$).*)";`,
          `const PATH = "/[locale]/booking";`,
          "const el = <p id={`profile-${field}`} className=\"data-[state=open]:flex aria-[expanded=true]:block\" />;",
        ].join("\n"),
      ),
    ).toEqual([]);
  });

  // N6
  it("test_css_custom_property_definitions_and_non_lengths_are_not_flagged", () => {
    expect(
      foundInCss(
        [
          ":root { --background: #ffffff; --radius-button: calc(infinity * 1px); }",
          "@theme static { --spacing-header: 3rem; --color-bg: #F4EDE3; }",
          "body { background: var(--background); }",
          ".x { transition: transform 200ms ease-out; transform: scaleX(0.9); }",
        ].join("\n"),
      ),
    ).toEqual([]);
  });

  // N7
  it("test_css_variable_shorthand_is_not_flagged", () => {
    expect(found(`<div className="w-(--panel-width) gap-(--home-section-gap) h-(--x)" />`)).toEqual(
      [],
    );
  });

  // N8
  it("test_zero_steps_and_rounded_none_are_not_flagged", () => {
    expect(found(`<div className="p-0 m-0 gap-0 rounded-none" />`)).toEqual([]);
  });
});

describe("compareWithExceptions", () => {
  // R1
  it("test_a_count_that_grows_fails_with_every_finding_of_that_category", () => {
    const messages = compareWithExceptions(
      {
        "app/A.tsx": [
          finding("palette-colour", 3, "bg-zinc-100"),
          finding("palette-colour", 7, "text-zinc-500"),
        ],
      },
      { "app/A.tsx": { "palette-colour": 1 } },
    );
    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatch(/app\/A\.tsx: palette-colour 1 → 2/);
    expect(messages[0]).toMatch(/may only shrink/);
    expect(messages[0]).toMatch(/3\s+bg-zinc-100\s+hint for bg-zinc-100/);
    expect(messages[0]).toMatch(/7\s+text-zinc-500\s+hint for text-zinc-500/);
  });

  // R2
  it("test_a_new_file_with_findings_fails", () => {
    const messages = compareWithExceptions(
      { "app/B.tsx": [finding("text-size", 12, "text-sm")] },
      {},
    );
    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatch(/app\/B\.tsx/);
    expect(messages[0]).toMatch(/not in the list/);
    expect(messages[0]).toMatch(/12\s+text-sm\s+hint for text-sm/);
  });

  // R3
  it("test_a_drop_the_list_was_not_lowered_for_fails", () => {
    const messages = compareWithExceptions(
      { "app/A.tsx": [finding("palette-colour", 3, "bg-zinc-100")] },
      { "app/A.tsx": { "palette-colour": 2 } },
    );
    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatch(/app\/A\.tsx: palette-colour 2 → 1/);
    expect(messages[0]).toMatch(/lower it to 1/);
  });

  // R4
  it("test_a_stale_entry_or_category_fails", () => {
    const messages = compareWithExceptions(
      { "app/A.tsx": [finding("palette-colour", 3, "bg-zinc-100")] },
      { "app/Gone.tsx": { radius: 1 }, "app/A.tsx": { "palette-colour": 1, radius: 1 } },
    );
    expect(messages).toHaveLength(2);
    expect(messages).toEqual(
      expect.arrayContaining([
        expect.stringMatching(/app\/Gone\.tsx.*remove its entry/),
        expect.stringMatching(/app\/A\.tsx: radius 1 → 0.*remove radius/),
      ]),
    );
  });

  // R5
  it("test_an_exact_match_passes", () => {
    expect(
      compareWithExceptions(
        {
          "app/A.tsx": [
            finding("palette-colour", 3, "bg-zinc-100"),
            finding("palette-colour", 4, "bg-zinc-200"),
          ],
        },
        { "app/A.tsx": { "palette-colour": 2 } },
      ),
    ).toEqual([]);
  });
});
