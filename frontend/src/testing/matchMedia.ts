/**
 * `window.matchMedia` for jsdom tests (jsdom has none), answering width
 * queries against a viewport width in px. It reads `min-width` / `max-width`
 * and the range forms `width >=` / `width <=`, in px or rem (1rem = 16px, the
 * browser default font size), joined by `and`. A query it cannot parse
 * throws instead of answering "no match", so a changed query in the
 * component cannot silently turn every desktop test into a phone test.
 */
import { vi } from "vitest";

const REM_PX = 16;

const FEATURE = /^\(\s*(min-width|max-width)\s*:\s*(\d+(?:\.\d+)?)(px|rem)\s*\)$/;
const RANGE = /^\(\s*width\s*(>=|<=)\s*(\d+(?:\.\d+)?)(px|rem)\s*\)$/;

const toPx = (value: string, unit: string): number => Number(value) * (unit === "rem" ? REM_PX : 1);

/** Whether a viewport `width` px wide matches `query`; throws if unparsable. */
export function matchesWidthQuery(query: string, width: number): boolean {
  const parts = query.trim().split(/\s+and\s+/);
  return parts
    .map((part) => {
      const feature = FEATURE.exec(part);
      if (feature !== null) {
        const px = toPx(feature[2], feature[3]);
        return feature[1] === "min-width" ? width >= px : width <= px;
      }
      const range = RANGE.exec(part);
      if (range !== null) {
        const px = toPx(range[2], range[3]);
        return range[1] === ">=" ? width >= px : width <= px;
      }
      throw new Error(`matchMedia stub cannot parse the query: ${query}`);
    })
    .every(Boolean);
}

/** Replace `window.matchMedia` with a stub reading the width `viewportWidth()` returns. */
export function stubMatchMedia(viewportWidth: () => number): void {
  window.matchMedia = vi.fn(
    (query: string) =>
      ({
        matches: matchesWidthQuery(query, viewportWidth()),
        media: query,
        onchange: null,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }) as unknown as MediaQueryList,
  );
}
