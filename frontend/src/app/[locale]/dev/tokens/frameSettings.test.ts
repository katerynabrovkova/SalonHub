import { describe, expect, it } from "vitest";

import { BUTTON_SHAPES, HEADING_FONTS, PALETTES } from "@/lib/theme/salonLook";

import {
  FRAME_VIEWS,
  frameAddress,
  type FrameSettings,
  parseFrameSettings,
} from "./frameSettings";

// docs/DECISIONS.md § Frontend › "Design system", Verification: each frame's
// settings travel in query parameters, parsed through the existing salon-look
// and theme allowlists. An unknown value falls back to that field's default
// (the look's defaults, the device theme, the colours view); a repeated
// parameter rejects the address. Parameter names are written out here.

const DEFAULTS: FrameSettings = {
  view: "colours",
  theme: null,
  palette: "bordo-cream",
  buttonShape: "round",
  headingFont: "yeseva-one",
};

const VALID = {
  view: "type",
  theme: "dark",
  palette: "wine-ivory",
  "button-shape": "soft",
  "heading-font": "lora",
};

const PARSED_VALID: FrameSettings = {
  view: "type",
  theme: "dark",
  palette: "wine-ivory",
  buttonShape: "soft",
  headingFont: "lora",
};

describe("parseFrameSettings", () => {
  it("test_no_parameters_give_the_defaults", () => {
    expect(parseFrameSettings({})).toEqual(DEFAULTS);
  });

  it("test_valid_parameters_are_read", () => {
    expect(parseFrameSettings(VALID)).toEqual(PARSED_VALID);
  });

  it.each([
    ...FRAME_VIEWS.map((value) => ({ param: "view", value, field: "view" })),
    { param: "theme", value: "light", field: "theme" },
    { param: "theme", value: "dark", field: "theme" },
    ...PALETTES.map((value) => ({ param: "palette", value, field: "palette" })),
    ...BUTTON_SHAPES.map((value) => ({ param: "button-shape", value, field: "buttonShape" })),
    ...HEADING_FONTS.map((value) => ({ param: "heading-font", value, field: "headingFont" })),
  ])("test_every_allowlisted_value_is_read_($param=$value)", ({ param, value, field }) => {
    expect(parseFrameSettings({ [param]: value })).toEqual({ ...DEFAULTS, [field]: value });
  });

  // One unknown value next to valid ones: only that field falls back.
  it.each([
    { param: "view", value: "palettes", field: "view" },
    { param: "theme", value: "auto", field: "theme" },
    { param: "theme", value: "Dark", field: "theme" },
    { param: "palette", value: "red", field: "palette" },
    { param: "button-shape", value: "square", field: "buttonShape" },
    { param: "heading-font", value: "Lora", field: "headingFont" },
    { param: "heading-font", value: "", field: "headingFont" },
  ])("test_an_unknown_value_falls_back_to_its_default_($param=$value)", ({ param, value, field }) => {
    expect(parseFrameSettings({ ...VALID, [param]: value })).toEqual({
      ...PARSED_VALID,
      [field]: DEFAULTS[field as keyof FrameSettings],
    });
  });

  it.each(["view", "theme", "palette", "button-shape", "heading-font"])(
    "test_a_repeated_parameter_is_rejected_(%s)",
    (param) => {
      const value = VALID[param as keyof typeof VALID];
      expect(parseFrameSettings({ ...VALID, [param]: [value, value] })).toBeNull();
    },
  );

  // Only the frame's own names are read: not the look's API field names, not
  // the proxy's header names.
  it("test_other_parameter_names_are_ignored", () => {
    expect(
      parseFrameSettings({
        button_shape: "soft",
        heading_font: "lora",
        "x-salon-palette": "wine-ivory",
        data_theme: "dark",
      }),
    ).toEqual(DEFAULTS);
  });
});

describe("frameAddress", () => {
  const query = (address: string): Record<string, string | string[]> => {
    const record: Record<string, string | string[]> = {};
    for (const [name, value] of new URL(address, "http://localhost").searchParams) {
      const seen = record[name];
      record[name] = seen === undefined ? value : [seen, value].flat();
    }
    return record;
  };

  it.each(["uk", "en", "ka", "ru"] as const)(
    "test_the_address_is_the_frame_route_in_the_given_language_(%s)",
    (language) => {
      expect(new URL(frameAddress(language, {}), "http://localhost").pathname).toBe(
        `/${language}/dev/tokens/frame`,
      );
    },
  );

  it("test_the_address_parses_back_to_its_settings", () => {
    const address = frameAddress("en", PARSED_VALID);

    expect(parseFrameSettings(query(address))).toEqual(PARSED_VALID);
  });

  it("test_a_setting_left_out_is_not_written", () => {
    const address = frameAddress("uk", { view: "shape", buttonShape: "soft" });

    expect(query(address)).toEqual({ view: "shape", "button-shape": "soft" });
  });
});
