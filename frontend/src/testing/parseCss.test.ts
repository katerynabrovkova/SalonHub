import { describe, expect, it } from "vitest";

import { parseCssRules } from "@/testing/parseCss";

// The shared parser of the tests that read CSS source (docs/DECISIONS.md §
// Frontend › "Design system", Verification). CSS allows the last declaration
// of a block without a final ";", so the parser must return it too.

describe("parseCssRules", () => {
  it("test_last_declaration_without_semicolon_is_returned_also_when_nested", () => {
    expect(
      parseCssRules(".a { padding: 4px; color: #fff }\n@media (x) { .b { margin: 0 } }"),
    ).toEqual([
      {
        path: [".a"],
        declarations: [
          ["padding", "4px"],
          ["color", "#fff"],
        ],
      },
      { path: ["@media (x)"], declarations: [] },
      { path: ["@media (x)", ".b"], declarations: [["margin", "0"]] },
    ]);
  });
});
