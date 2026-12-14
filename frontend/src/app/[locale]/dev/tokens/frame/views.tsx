"use client";

import { type ReactNode, type RefObject, useEffect, useRef } from "react";

import type { SalonLook } from "@/lib/theme/salonLook";

import {
  BUTTON_SIZES,
  type ButtonSize,
  COLOUR_ROLES,
  type ColourRole,
  RADIUS_ROLES,
  type RadiusRole,
  SHADOW_CLASS,
  SHADOW_LEVELS,
  type ShadowLevel,
  TEXT_ROLES,
  type TextRole,
} from "../tokenNames";

/**
 * The four frame views of the token showcase (docs/DECISIONS.md § Frontend ›
 * "Design system", Verification). Every sample carries `data-sample` and
 * shows the value the browser actually computed for it, so a token that
 * does not reach its class is visible. Token classes only: every class is
 * written out in full (Tailwind never generates a class built at runtime),
 * and the hardcoded-values test scans this file with no exception entry.
 */

const COLOUR_CLASS: Record<ColourRole, string> = {
  bg: "bg-bg",
  card: "bg-card",
  raised: "bg-raised",
  ink: "bg-ink",
  muted: "bg-muted",
  line: "bg-line",
  accent: "bg-accent",
  "accent-text": "bg-accent-text",
  "on-accent": "bg-on-accent",
  error: "bg-error",
  success: "bg-success",
};

/** Sizes only: every role in the body font at its default weight. Which roles
 * take the heading font (or another weight) is decided with the components in
 * Stage 20, so the type frame must not suggest it; the heading fonts have
 * their own frames. */
const TEXT_CLASS: Record<TextRole, string> = {
  title: "text-title",
  "window-title": "text-window-title",
  subtitle: "text-subtitle",
  "card-title": "text-card-title",
  "state-title": "text-state-title",
  lead: "text-lead",
  body: "text-body",
  secondary: "text-secondary",
  hint: "text-hint",
  small: "text-small",
  input: "text-input",
  rating: "text-rating",
  logo: "text-logo",
  tag: "text-tag",
  "button-large": "text-button-large",
  "button-medium": "text-button-medium",
  "button-small": "text-button-small",
};

const RADIUS_CLASS: Record<RadiusRole, string> = {
  control: "rounded-control",
  card: "rounded-card",
  window: "rounded-window",
  sheet: "rounded-sheet",
  button: "rounded-button",
};

/** Filled buttons only (components.md § "Buttons"): the outline style is not
 * in the approved mockups or the design docs. */
const BUTTON_CLASS: Record<ButtonSize, string> = {
  large: "h-12.5 px-6 rounded-button bg-accent text-on-accent text-button-large font-medium",
  medium: "h-11 px-6 rounded-button bg-accent text-on-accent text-button-medium font-medium",
  small: "h-9 px-4 rounded-button bg-accent text-on-accent text-button-small font-medium",
};

/** A sample's name: its group and its token, joined with a hyphen. */
const sampleName = (...parts: string[]): string => parts.join("-");

/**
 * Shows the computed `properties` (space-separated) of the element on
 * `target` in the element on `output`. Written into the DOM directly, not
 * through state: the value comes from the browser, outside React. Re-read
 * when <html>'s attributes change (FrameLook, a theme switch) and on resize
 * (the type scale switches at lg).
 */
function useShownValue<T extends HTMLElement>(
  properties: string,
): { target: RefObject<T | null>; output: RefObject<HTMLOutputElement | null> } {
  const target = useRef<T>(null);
  const output = useRef<HTMLOutputElement>(null);
  useEffect(() => {
    const element = target.current;
    const shown = output.current;
    if (element === null || shown === null) {
      return;
    }
    const read = () => {
      const style = getComputedStyle(element);
      shown.textContent = properties
        .split(" ")
        .map((name) => `${name}: ${style.getPropertyValue(name) || "(none)"}`)
        .join("\n");
    };
    read();
    const observer = new MutationObserver(read);
    observer.observe(document.documentElement, { attributes: true });
    window.addEventListener("resize", read);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", read);
    };
  }, [properties]);
  return { target, output };
}

function Shown({ output }: { output: RefObject<HTMLOutputElement | null> }): ReactNode {
  return <output ref={output} className="block whitespace-pre-wrap break-all text-small text-muted" />;
}

function Label({ children }: { children: ReactNode }): ReactNode {
  return <span className="text-hint font-medium text-ink">{children}</span>;
}

function Section({ title, children }: { title: string; children: ReactNode }): ReactNode {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-secondary font-medium text-muted">{title}</h2>
      {children}
    </section>
  );
}

/** Stripes and blocks in the palette's own roles, so blur, transparency and
 * the glass-float border are visible over them. */
function BusyBackground({ children }: { children: ReactNode }): ReactNode {
  return (
    <div className="relative h-40 overflow-hidden rounded-card">
      <div className="absolute inset-0 grid grid-cols-4 grid-rows-2">
        <div className="bg-accent" />
        <div className="bg-ink" />
        <div className="bg-card" />
        <div className="bg-muted" />
        <div className="bg-muted" />
        <div className="bg-card" />
        <div className="bg-ink" />
        <div className="bg-accent" />
      </div>
      <p className="absolute inset-x-0 top-1/2 -translate-y-1/2 text-center font-heading text-title text-on-accent">
        BellaBeauty
      </p>
      {children}
    </div>
  );
}

function ColourSample({ role }: { role: ColourRole }): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>("background-color");
  return (
    <div data-sample={sampleName("color", role)} className="flex flex-col gap-1">
      <div ref={target} className={`h-12 rounded-control border border-line ${COLOUR_CLASS[role]}`} />
      <Label>{role}</Label>
      <Shown output={output} />
    </div>
  );
}

function ShadowSample({ level }: { level: ShadowLevel }): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>("box-shadow");
  return (
    <div data-sample={SHADOW_CLASS[level]} className="flex flex-col gap-2">
      <div ref={target} className={`h-16 rounded-card bg-card ${SHADOW_CLASS[level]}`} />
      <Label>{SHADOW_CLASS[level]}</Label>
      <Shown output={output} />
    </div>
  );
}

function GlassWindowSample(): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>("background-color backdrop-filter");
  return (
    <div data-sample={sampleName("surface", "glass-window")} className="flex flex-col gap-2">
      <BusyBackground>
        <div
          ref={target}
          className="glass-window absolute inset-x-6 inset-y-6 flex items-center justify-center rounded-window shadow-window"
        >
          <span className="text-card-title font-medium text-ink">Window</span>
        </div>
      </BusyBackground>
      <Label>glass-window</Label>
      <Shown output={output} />
    </div>
  );
}

function GlassFloatSample(): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>(
    "background-color border-top backdrop-filter",
  );
  return (
    <div data-sample={sampleName("surface", "glass-float")} className="flex flex-col gap-2">
      <BusyBackground>
        <div
          ref={target}
          className="glass-float absolute inset-x-6 top-1/2 flex h-12 -translate-y-1/2 items-center justify-center rounded-button shadow-float"
        >
          <span className="text-body text-ink">Capsule message</span>
        </div>
      </BusyBackground>
      <Label>glass-float</Label>
      <Shown output={output} />
    </div>
  );
}

function FieldSample(): ReactNode {
  const { target, output } = useShownValue<HTMLInputElement>("background-color border-radius");
  return (
    <div data-sample={sampleName("surface", "field")} className="flex flex-col gap-2">
      <input
        ref={target}
        readOnly
        aria-label="Field sample"
        value="Field text"
        className="field h-12.5 w-full px-4 text-input text-ink"
      />
      <Label>field</Label>
      <Shown output={output} />
    </div>
  );
}

function OverlaySample(): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>("background-color backdrop-filter");
  return (
    <div data-sample={sampleName("surface", "overlay")} className="flex flex-col gap-2">
      <BusyBackground>
        <div ref={target} className="overlay absolute inset-0" />
      </BusyBackground>
      <Label>overlay</Label>
      <Shown output={output} />
    </div>
  );
}

function CardSample(): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>("background-color border-radius");
  return (
    <div data-sample="card" className="flex flex-col gap-2">
      <div ref={target} className="flex flex-col gap-1 rounded-card bg-card p-4">
        <span className="text-card-title font-medium text-ink">Card</span>
        <span className="text-secondary text-muted">Manicure · 60 min</span>
      </div>
      <div className="flex flex-col gap-1 rounded-card bg-raised p-4 shadow-soft">
        <span className="text-card-title font-medium text-ink">Raised card</span>
        <span className="text-secondary text-muted">With shadow-soft</span>
      </div>
      <Shown output={output} />
    </div>
  );
}

function FieldErrorSample(): ReactNode {
  const { target, output } = useShownValue<HTMLParagraphElement>("color font-weight");
  return (
    <div data-sample="field-error" className="flex flex-col gap-2">
      <label className="flex flex-col gap-2">
        <span className="text-hint text-muted">Password</span>
        <input
          readOnly
          type="password"
          value="short"
          className="field h-12.5 w-full px-4 text-input text-ink"
        />
      </label>
      <p ref={target} className="text-hint font-medium text-error">
        At least 8 characters.
      </p>
      <Shown output={output} />
    </div>
  );
}

function RetryLinkSample(): ReactNode {
  const { target, output } = useShownValue<HTMLButtonElement>("color text-decoration-line");
  return (
    <div data-sample="retry-link" className="flex flex-col items-start gap-2">
      <button ref={target} type="button" className="text-body text-error">
        Try again
      </button>
      <Shown output={output} />
    </div>
  );
}

/** Colour roles, shadow levels, glass, field, overlay, a card, a field with
 * an error and the retry link, in the frame's palette and theme. */
export function ColoursView(): ReactNode {
  return (
    <div className="flex flex-col gap-8">
      <Section title="Colour roles">
        <div className="grid grid-cols-2 gap-3">
          {COLOUR_ROLES.map((role) => (
            <ColourSample key={role} role={role} />
          ))}
        </div>
      </Section>
      <Section title="Shadows">
        <div className="grid grid-cols-2 gap-6">
          {SHADOW_LEVELS.map((level) => (
            <ShadowSample key={level} level={level} />
          ))}
        </div>
      </Section>
      <Section title="Glass, field and overlay">
        <GlassWindowSample />
        <GlassFloatSample />
        <FieldSample />
        <OverlaySample />
      </Section>
      <Section title="Cards">
        <CardSample />
      </Section>
      <Section title="Field with an error">
        <FieldErrorSample />
      </Section>
      <Section title="Retry link">
        <RetryLinkSample />
      </Section>
    </div>
  );
}

function TextSample({ role }: { role: TextRole }): ReactNode {
  const { target, output } = useShownValue<HTMLParagraphElement>("font-size line-height font-family");
  return (
    <div data-sample={sampleName("text", role)} className="flex flex-col gap-1 border-b border-line pb-3">
      <Label>{role}</Label>
      <p ref={target} className={`font-sans font-normal text-ink ${TEXT_CLASS[role]}`}>
        Manicure · Манікюр 4,9
      </p>
      <Shown output={output} />
    </div>
  );
}

/** The text sizes. */
export function TypeView(): ReactNode {
  return (
    <Section title="Type scale (sizes only, every role in the body font)">
      <div className="flex flex-col gap-4">
        {TEXT_ROLES.map((role) => (
          <TextSample key={role} role={role} />
        ))}
      </div>
    </Section>
  );
}

function FontSample({
  name,
  label,
  className,
  text,
}: {
  name: string;
  label: string;
  className: string;
  text: string;
}): ReactNode {
  const { target, output } = useShownValue<HTMLParagraphElement>("font-family font-weight");
  return (
    <div data-sample={name} className="flex flex-col gap-1">
      <Label>{label}</Label>
      <p ref={target} className={`text-ink ${className}`}>
        {text}
      </p>
      <Shown output={output} />
    </div>
  );
}

/** The heading font, body text and a Georgian line. */
export function FontView({ headingFont }: { headingFont: SalonLook["headingFont"] }): ReactNode {
  return (
    <Section title="Fonts">
      <div className="flex flex-col gap-6">
        <FontSample
          name={sampleName("font", headingFont)}
          label={headingFont}
          className="font-heading text-title"
          text="BellaBeauty · Салон краси"
        />
        <FontSample
          name="font-body"
          label="Body"
          className="font-sans text-body"
          text="Book a manicure online. Запис на манікюр онлайн, 4,9 ★"
        />
        <FontSample
          name="font-georgian"
          label="Georgian"
          className="font-heading text-subtitle"
          text="სილამაზის სალონი · ონლაინ ჩაწერა"
        />
      </div>
    </Section>
  );
}

function RadiusSample({ role }: { role: RadiusRole }): ReactNode {
  const { target, output } = useShownValue<HTMLDivElement>("border-radius");
  return (
    <div data-sample={sampleName("radius", role)} className="flex flex-col gap-2">
      <div ref={target} className={`h-16 border border-line bg-card ${RADIUS_CLASS[role]}`} />
      <Label>{RADIUS_CLASS[role]}</Label>
      <Shown output={output} />
    </div>
  );
}

function ButtonSample({ size }: { size: ButtonSize }): ReactNode {
  const { target, output } = useShownValue<HTMLButtonElement>("border-radius font-size height");
  return (
    <div data-sample={sampleName("button", size)} className="flex flex-col items-start gap-2">
      <Label>{size}</Label>
      <button ref={target} type="button" className={BUTTON_CLASS[size]}>
        Book now
      </button>
      <Shown output={output} />
    </div>
  );
}

/** The radii and the three button sizes, in the frame's button shape. */
export function ShapeView(): ReactNode {
  return (
    <div className="flex flex-col gap-8">
      <Section title="Radii">
        <div className="grid grid-cols-2 gap-4">
          {RADIUS_ROLES.map((role) => (
            <RadiusSample key={role} role={role} />
          ))}
        </div>
      </Section>
      <Section title="Buttons">
        {BUTTON_SIZES.map((size) => (
          <ButtonSample key={size} size={size} />
        ))}
      </Section>
    </div>
  );
}
