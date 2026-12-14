// @vitest-environment jsdom
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";

import { HEADING_FONTS } from "@/lib/theme/salonLook";

import {
  BUTTON_SIZES,
  COLOUR_ROLES,
  RADIUS_ROLES,
  SHADOW_LEVELS,
  SURFACES,
  TEXT_ROLES,
} from "../tokenNames";
import { ColoursView, FontView, ShapeView, TypeView } from "./views";

// docs/DECISIONS.md § Frontend › "Design system", Verification: the showcase
// shows every role, font and shape. Each view renders exactly one
// [data-sample] per item (the role lists are checked against the CSS in
// tokenNames.test.ts), and each sample uses its own token class, so a sample
// cannot show a token other than the one it is named after.

/** The data-sample values in render order. */
function samplesOf(view: ReactNode): { names: string[]; container: HTMLElement } {
  const { container } = render(view);
  const names = [...container.querySelectorAll<HTMLElement>("[data-sample]")].map(
    (element) => element.dataset.sample ?? "",
  );
  return { names, container };
}

function sample(container: HTMLElement, name: string): HTMLElement {
  const element = container.querySelector<HTMLElement>(`[data-sample="${name}"]`);
  expect(element, name).not.toBeNull();
  return element as HTMLElement;
}

/** The sample, or an element inside it, has every one of `classes`. */
function usesClasses(element: HTMLElement, ...classes: string[]): boolean {
  // Token class names are plain words and dashes: no escaping needed.
  const selector = classes.map((name) => `.${name}`).join("");
  return element.matches(selector) || element.querySelector(selector) !== null;
}

function expectExactlyOnce(names: string[], expected: string[]): void {
  // Guard: an empty role list would make the comparison vacuous.
  expect(expected.length).toBeGreaterThan(0);
  expect([...names].sort()).toEqual([...expected].sort());
  expect(new Set(names).size).toBe(names.length);
}

describe("ColoursView", () => {
  const expected = [
    ...COLOUR_ROLES.map((role) => `color-${role}`),
    ...SHADOW_LEVELS.map((level) => `shadow-${level}`),
    ...SURFACES.map((surface) => `surface-${surface}`),
    "card",
    "field-error",
    "retry-link",
  ];

  it("test_one_sample_per_colour_role_shadow_level_and_surface", () => {
    expect(COLOUR_ROLES.length).toBeGreaterThan(0);
    expect(SHADOW_LEVELS.length).toBeGreaterThan(0);
    expect(SURFACES.length).toBeGreaterThan(0);

    expectExactlyOnce(samplesOf(<ColoursView />).names, expected);
  });

  it("test_each_colour_sample_fills_with_its_role", () => {
    const { container } = samplesOf(<ColoursView />);

    expect(COLOUR_ROLES.length).toBeGreaterThan(0);
    for (const role of COLOUR_ROLES) {
      expect(usesClasses(sample(container, `color-${role}`), `bg-${role}`), role).toBe(true);
    }
  });

  it("test_each_shadow_sample_uses_its_level", () => {
    const { container } = samplesOf(<ColoursView />);

    expect(SHADOW_LEVELS.length).toBeGreaterThan(0);
    for (const level of SHADOW_LEVELS) {
      expect(usesClasses(sample(container, `shadow-${level}`), `shadow-${level}`), level).toBe(true);
    }
  });

  it("test_each_surface_sample_uses_its_class", () => {
    const { container } = samplesOf(<ColoursView />);

    expect(SURFACES.length).toBeGreaterThan(0);
    for (const surface of SURFACES) {
      expect(usesClasses(sample(container, `surface-${surface}`), surface), surface).toBe(true);
    }
  });

  it("test_the_card_sample_is_a_card", () => {
    const { container } = samplesOf(<ColoursView />);

    expect(usesClasses(sample(container, "card"), "bg-card", "rounded-card")).toBe(true);
  });

  // docs/design/components.md § "Fields": the field does not change on
  // error; the line under it shows the error in the error colour.
  it("test_the_field_error_sample_has_a_field_and_an_error_line", () => {
    const element = sample(samplesOf(<ColoursView />).container, "field-error");

    expect(usesClasses(element, "field")).toBe(true);
    expect(usesClasses(element, "text-error")).toBe(true);
  });

  // docs/design/components.md § "Buttons": "Спробувати ще раз" is error
  // colour, no underline.
  it("test_the_retry_link_is_error_coloured_without_underline", () => {
    const element = sample(samplesOf(<ColoursView />).container, "retry-link");

    expect(usesClasses(element, "text-error")).toBe(true);
    expect(usesClasses(element, "underline")).toBe(false);
  });
});

describe("TypeView", () => {
  it("test_one_sample_per_text_size", () => {
    expectExactlyOnce(
      samplesOf(<TypeView />).names,
      TEXT_ROLES.map((role) => `text-${role}`),
    );
  });

  it("test_each_sample_uses_its_text_size", () => {
    const { container } = samplesOf(<TypeView />);

    expect(TEXT_ROLES.length).toBeGreaterThan(0);
    for (const role of TEXT_ROLES) {
      expect(usesClasses(sample(container, `text-${role}`), `text-${role}`), role).toBe(true);
    }
  });

  // Sizes only: which roles take the heading font is decided with the
  // components in Stage 20, so every role is shown in the body font.
  it("test_every_text_size_is_shown_in_the_body_font", () => {
    const { container } = samplesOf(<TypeView />);

    expect(container.querySelector(".font-heading")).toBeNull();
    expect(TEXT_ROLES.length).toBeGreaterThan(0);
    for (const role of TEXT_ROLES) {
      expect(usesClasses(sample(container, `text-${role}`), "font-sans", `text-${role}`), role).toBe(
        true,
      );
    }
  });
});

describe("FontView", () => {
  it.each(HEADING_FONTS)("test_one_sample_for_the_heading_font_body_and_georgian_(%s)", (font) => {
    expectExactlyOnce(samplesOf(<FontView headingFont={font} />).names, [
      `font-${font}`,
      "font-body",
      "font-georgian",
    ]);
  });

  it("test_the_heading_sample_uses_the_heading_font", () => {
    const { container } = samplesOf(<FontView headingFont="prata" />);

    expect(usesClasses(sample(container, "font-prata"), "font-heading")).toBe(true);
  });

  it("test_the_georgian_sample_has_georgian_letters", () => {
    const { container } = samplesOf(<FontView headingFont="yeseva-one" />);

    expect(sample(container, "font-georgian").textContent).toMatch(/[ა-ჿ]/);
  });
});

describe("ShapeView", () => {
  it("test_one_sample_per_radius_and_button_size", () => {
    expect(RADIUS_ROLES.length).toBeGreaterThan(0);
    expect(BUTTON_SIZES.length).toBeGreaterThan(0);

    expectExactlyOnce(samplesOf(<ShapeView />).names, [
      ...RADIUS_ROLES.map((role) => `radius-${role}`),
      ...BUTTON_SIZES.map((size) => `button-${size}`),
    ]);
  });

  it("test_each_radius_sample_uses_its_radius", () => {
    const { container } = samplesOf(<ShapeView />);

    expect(RADIUS_ROLES.length).toBeGreaterThan(0);
    for (const role of RADIUS_ROLES) {
      expect(usesClasses(sample(container, `radius-${role}`), `rounded-${role}`), role).toBe(true);
    }
  });

  // Buttons follow the salon's shape through rounded-button (filled: accent
  // fill, on-accent text).
  it("test_each_button_sample_is_a_filled_button_of_its_size", () => {
    const { container } = samplesOf(<ShapeView />);

    expect(BUTTON_SIZES.length).toBeGreaterThan(0);
    for (const size of BUTTON_SIZES) {
      expect(
        usesClasses(
          sample(container, `button-${size}`),
          "rounded-button",
          "bg-accent",
          "text-on-accent",
          `text-button-${size}`,
        ),
        size,
      ).toBe(true);
    }
  });

  // Only the filled button: the outline style is not in the approved mockups
  // or the design docs.
  it("test_each_button_sample_has_only_the_filled_button", () => {
    const { container } = samplesOf(<ShapeView />);

    expect(BUTTON_SIZES.length).toBeGreaterThan(0);
    for (const size of BUTTON_SIZES) {
      const buttons = sample(container, `button-${size}`).querySelectorAll("button");
      expect(buttons, size).toHaveLength(1);
      expect(buttons[0].classList.contains("bg-accent"), size).toBe(true);
    }
    expect(container.querySelector(".border-accent")).toBeNull();
  });
});
