import type { ReactNode } from "react";

import type { Language } from "@/lib/i18n/languages";
import { usePageLanguage } from "@/lib/i18n/usePageLanguage";
import { BUTTON_SHAPES, HEADING_FONTS, PALETTES } from "@/lib/theme/salonLook";

import { frameAddress, type FrameSettings } from "./frameSettings";
import {
  COLOUR_ROLES,
  RADIUS_ROLES,
  SHADOW_CLASS,
  SHADOW_LEVELS,
  SURFACES,
  TEXT_ROLES,
} from "./tokenNames";

/**
 * The development-only token showcase (docs/DECISIONS.md § Frontend ›
 * "Design system", Verification), behind the `/dev` layout gate. Tokens live
 * on <html>, so each variant is an iframe whose address carries its settings
 * (frameSettings.ts), in the page language; the Georgian frame is a `/ka/`
 * address. The phone frames are w-sm; the desktop type frame is 72rem
 * (w-6xl), because a scrollbar inside a 64rem frame would push its width
 * below lg. Frames have fixed heights and scroll. Labels are plain English,
 * not messages. Below the frames, the list of token names.
 */

interface FrameSpec {
  title: string;
  language: Language;
  settings: Partial<FrameSettings>;
  /** Width and fixed height, written out in full for Tailwind. */
  size: string;
}

const PHONE_TALL = "w-sm h-160";
const PHONE_SHORT = "w-sm h-80";
const DESKTOP_TALL = "w-6xl h-160";

function frameSections(language: Language): { title: string; frames: FrameSpec[] }[] {
  return [
    {
      title: "Palettes, light and dark",
      frames: PALETTES.flatMap((palette) =>
        (["light", "dark"] as const).map((theme) => ({
          title: `Palette ${palette}, ${theme}`,
          language,
          settings: { view: "colours" as const, palette, theme },
          size: PHONE_TALL,
        })),
      ),
    },
    {
      title: "Type scale (sizes only)",
      frames: [
        {
          title: "Type scale, phone, sizes only",
          language,
          settings: { view: "type" },
          size: PHONE_TALL,
        },
        {
          title: "Type scale, desktop, sizes only",
          language,
          settings: { view: "type" },
          size: DESKTOP_TALL,
        },
      ],
    },
    {
      title: "Heading fonts",
      frames: HEADING_FONTS.map((headingFont) => ({
        title: `Heading font ${headingFont}`,
        language,
        settings: { view: "font" as const, headingFont },
        size: PHONE_SHORT,
      })),
    },
    {
      title: "Georgian",
      frames: [
        {
          title: "Georgian page",
          language: "ka",
          settings: { view: "font" },
          size: PHONE_SHORT,
        },
      ],
    },
    {
      title: "Button shape",
      frames: BUTTON_SHAPES.map((buttonShape) => ({
        title: `Button shape ${buttonShape}`,
        language,
        settings: { view: "shape" as const, buttonShape },
        size: PHONE_TALL,
      })),
    },
  ];
}

/** Token rows: the custom property without its "--" (the glass, field and
 * overlay classes by their utility name). */
interface TokenRow {
  name: string;
  /** What the row shows: the custom property, or the class. */
  shown: string;
}

const property = (prefix: string, role: string): TokenRow => {
  const name = [prefix, role].join("-");
  return { name, shown: `--${name}` };
};

const TOKEN_GROUPS: { title: string; rows: TokenRow[] }[] = [
  { title: "Colours", rows: COLOUR_ROLES.map((role) => property("color", role)) },
  { title: "Text sizes", rows: TEXT_ROLES.map((role) => property("text", role)) },
  { title: "Radii", rows: RADIUS_ROLES.map((role) => property("radius", role)) },
  {
    title: "Shadows",
    rows: SHADOW_LEVELS.map((level) => ({
      name: SHADOW_CLASS[level],
      shown: `--${SHADOW_CLASS[level]}`,
    })),
  },
  {
    title: "Glass, field and overlay (classes)",
    rows: SURFACES.map((surface) => ({ name: surface, shown: surface })),
  },
];

export default function TokenShowcasePage(): ReactNode {
  const language = usePageLanguage();
  return (
    <main className="flex flex-1 flex-col gap-8 bg-bg p-6 text-ink">
      <h1 className="text-title font-heading">Design tokens</h1>
      {frameSections(language).map((section) => (
        <section key={section.title} className="flex flex-col gap-3">
          <h2 className="text-subtitle font-heading">{section.title}</h2>
          <div className="flex flex-wrap items-start gap-4">
            {section.frames.map((frame) => (
              <figure key={frame.title} className="flex flex-col gap-2">
                <figcaption className="text-hint font-medium text-muted">{frame.title}</figcaption>
                <iframe
                  title={frame.title}
                  src={frameAddress(frame.language, frame.settings)}
                  loading="lazy"
                  className={`${frame.size} rounded-card border border-line`}
                />
              </figure>
            ))}
          </div>
        </section>
      ))}
      <section className="flex flex-col gap-3">
        <h2 className="text-subtitle font-heading">Token names</h2>
        <div className="flex flex-wrap items-start gap-8">
          {TOKEN_GROUPS.map((group) => (
            <div key={group.title} className="flex flex-col gap-1">
              <h3 className="text-secondary font-medium text-muted">{group.title}</h3>
              <ul className="flex flex-col gap-1">
                {group.rows.map((row) => (
                  <li key={row.name} data-token-row={row.name} className="text-secondary">
                    <code>{row.shown}</code>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
