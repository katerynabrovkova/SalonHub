import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// next-intl's request config (docs/DECISIONS.md § Frontend › "Site language").
const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const nextConfig: NextConfig = {
  /* config options here */
};

export default withNextIntl(nextConfig);
