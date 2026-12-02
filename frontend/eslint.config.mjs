import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// docs/DECISIONS.md § Frontend › "Navigation". Every push/replace goes through
// useNavigatingRouter so it starts the navigation progress (17.6c), and
// links, redirects and the current path come from @/i18n/navigation so they
// keep the page's language prefix.
const ROUTER_FROM_NEXT = {
  name: "next/navigation",
  importNames: ["useRouter"],
  message:
    "Use useNavigatingRouter from @/lib/navigation/useNavigatingRouter, so the navigation progress starts and the language prefix is kept.",
};
const ROUTER_FROM_INTL = {
  name: "@/i18n/navigation",
  importNames: ["useRouter"],
  message:
    "Use useNavigatingRouter from @/lib/navigation/useNavigatingRouter, so the navigation progress starts.",
};
const PATHNAME_FROM_NEXT = {
  name: "next/navigation",
  importNames: ["usePathname"],
  message: "Use usePathname from @/i18n/navigation: it gives the path without the language prefix.",
};
const REDIRECT_FROM_NEXT = {
  name: "next/navigation",
  importNames: ["redirect", "permanentRedirect"],
  message: "Use redirect from @/i18n/navigation, so the language prefix is kept.",
};
const NEXT_LINK = {
  name: "next/link",
  message: "Use Link from @/i18n/navigation, so the language prefix is kept.",
};

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      "no-restricted-imports": [
        "error",
        {
          paths: [
            ROUTER_FROM_NEXT,
            ROUTER_FROM_INTL,
            PATHNAME_FROM_NEXT,
            REDIRECT_FROM_NEXT,
            NEXT_LINK,
          ],
        },
      ],
    },
  },
  // The one place that wraps the language-aware router.
  {
    files: ["src/lib/navigation/useNavigatingRouter.ts"],
    rules: {
      "no-restricted-imports": [
        "error",
        { paths: [ROUTER_FROM_NEXT, PATHNAME_FROM_NEXT, REDIRECT_FROM_NEXT, NEXT_LINK] },
      ],
    },
  },
  // The progress bar ends on any change of the real address, prefix
  // included, so it reads Next's own pathname.
  {
    files: ["src/app/NavigationProgress.tsx"],
    rules: {
      "no-restricted-imports": [
        "error",
        { paths: [ROUTER_FROM_NEXT, ROUTER_FROM_INTL, REDIRECT_FROM_NEXT, NEXT_LINK] },
      ],
    },
  },
  // docs/DECISIONS.md § Frontend › "Site language" / "API client": every
  // server-side backend URL is built by internalApiUrl, which always adds the
  // site language, so no other file reads INTERNAL_API_URL. Assigning it (a
  // test setting the env var) is not a read and stays allowed.
  {
    ignores: ["src/lib/api/internalApiUrl.ts", "src/lib/api/internalApiUrl.test.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector:
            "MemberExpression[object.object.name='process'][object.property.name='env'][property.name='INTERNAL_API_URL']:not(AssignmentExpression > MemberExpression.left)",
          message: "Build server-side backend URLs with internalApiUrl from @/lib/api/internalApiUrl.",
        },
        {
          selector:
            "MemberExpression[object.object.name='process'][object.property.name='env'][property.value='INTERNAL_API_URL']:not(AssignmentExpression > MemberExpression.left)",
          message: "Build server-side backend URLs with internalApiUrl from @/lib/api/internalApiUrl.",
        },
        {
          selector:
            "VariableDeclarator[init.object.name='process'][init.property.name='env'] > ObjectPattern > Property[key.name='INTERNAL_API_URL']",
          message: "Build server-side backend URLs with internalApiUrl from @/lib/api/internalApiUrl.",
        },
      ],
    },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
