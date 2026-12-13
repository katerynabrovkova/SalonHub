import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { HARDCODED_VALUE_EXCEPTIONS } from "@/testing/hardcodedValueExceptions";
import {
  type CategoryCounts,
  compareWithExceptions,
  listScannedFiles,
  scanTree,
} from "@/testing/scanHardcodedValues";

// docs/DECISIONS.md § Frontend › "Design system", Verification: no hardcoded
// colours or arbitrary sizes in the frontend source. Today's files are in
// src/testing/hardcodedValueExceptions.ts, which may only shrink and must be
// empty at the end of Stage 20; the generated palette CSS and its generator
// hold hex values by design and are never scanned or listed.
const SRC = fileURLToPath(new URL("../..", import.meta.url));

describe("no hardcoded values in the frontend source", () => {
  // T1
  it("test_tree_matches_the_exception_list_exactly", () => {
    const found = scanTree(SRC);
    expect(compareWithExceptions(found, HARDCODED_VALUE_EXCEPTIONS)).toEqual([]);
    // The same check without the comparison's messages, so a fault in the
    // comparison cannot pass the tree.
    const counts: Record<string, CategoryCounts> = {};
    for (const [path, findings] of Object.entries(found)) {
      for (const { category } of findings) {
        const file = (counts[path] ??= {});
        file[category] = (file[category] ?? 0) + 1;
      }
    }
    expect(counts).toEqual(HARDCODED_VALUE_EXCEPTIONS);
  });

  // T2
  it("test_exception_list_never_names_the_generated_palette_css_or_its_generator", () => {
    expect(
      Object.keys(HARDCODED_VALUE_EXCEPTIONS).filter((path) =>
        /palettes\.generated\.css$|generate-palette-css\.mjs$/.test(path),
      ),
    ).toEqual([]);
  });

  // T3
  it("test_scanned_files_are_the_production_source_and_globals_css", () => {
    const files = listScannedFiles(SRC);
    expect(files).toEqual(
      expect.arrayContaining([
        "app/[locale]/booking/page.tsx",
        "app/globals.css",
        "app/fonts.ts",
        "lib/routing/resolveSlugFromHost.ts",
        "proxy.ts",
      ]),
    );
    expect(files.filter((path) => /\.test\.tsx?$/.test(path))).toEqual([]);
    expect(files.filter((path) => path.startsWith("testing/"))).toEqual([]);
    expect(files).not.toContain("app/palettes.generated.css");
    expect(files.filter((path) => !/\.tsx?$/.test(path))).toEqual(["app/globals.css"]);
  });
});
