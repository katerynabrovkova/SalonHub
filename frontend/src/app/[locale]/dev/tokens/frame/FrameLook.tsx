"use client";

import { type ReactNode, useLayoutEffect } from "react";

import type { FrameSettings } from "../frameSettings";

/**
 * Applies a frame's theme and look to the frame's own <html>
 * (`data-theme`, `data-palette`, `data-button-shape`, `data-heading-font`),
 * client-side, without writing the theme cookie (docs/DECISIONS.md §
 * Frontend › "Design system", Verification): never `setTheme`, which
 * remembers the visitor's choice. No theme removes `data-theme`, so the
 * device setting applies. Renders nothing.
 *
 * A layout effect, so the attributes are set before the samples' passive
 * effects read their computed values.
 */
export default function FrameLook({ settings }: { settings: FrameSettings }): ReactNode {
  const { theme, palette, buttonShape, headingFont } = settings;
  useLayoutEffect(() => {
    const html = document.documentElement;
    if (theme === null) {
      html.removeAttribute("data-theme");
    } else {
      html.dataset.theme = theme;
    }
    html.dataset.palette = palette;
    html.dataset.buttonShape = buttonShape;
    html.dataset.headingFont = headingFont;
  }, [theme, palette, buttonShape, headingFont]);
  return null;
}
