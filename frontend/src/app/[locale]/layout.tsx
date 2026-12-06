import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { notFound } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { Suspense } from "react";
import "../globals.css";

import { isSupportedLanguage } from "@/lib/i18n/languages";
import { getServerSalonLook } from "@/lib/theme/serverSalonLook";
import { getServerTheme } from "@/lib/theme/serverTheme";

import AssistantWidgetLoader from "../AssistantWidgetLoader";
import { AuthProvider } from "../AuthContext";
import NavigationProgress from "../NavigationProgress";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "SalonHub",
  description: "Платформа онлайн-запису для салонів краси.",
};

/**
 * The root layout, under the language prefix (docs/DECISIONS.md § Frontend ›
 * "Site language"): `<html lang>` is the address language, and every page
 * gets next-intl's provider in it. The proxy only lets platform languages
 * through, so `notFound()` is a guard for a request that bypassed it.
 * NextIntlClientProvider is not a Suspense boundary, so the guest-token
 * scripts still reach the browser before hydration (see "Booking > Guest
 * token").
 *
 * `data-theme` is the visitor's light / dark choice from the `site_theme`
 * cookie, rendered only for a valid value (docs/DECISIONS.md § Frontend ›
 * "Design system"); without it the device setting applies, in CSS.
 * `data-palette`, `data-button-shape` and `data-heading-font` are the salon's
 * look from the proxy's headers, checked against the allowlists again; all
 * three are always rendered, a missing or unknown value as its default.
 */
export default async function RootLayout({ children, params }: LayoutProps<"/[locale]">) {
  const { locale } = await params;
  if (!isSupportedLanguage(locale)) {
    notFound();
  }
  const theme = await getServerTheme();
  const look = await getServerSalonLook();

  return (
    <html
      lang={locale}
      data-theme={theme ?? undefined}
      data-palette={look.palette}
      data-button-shape={look.buttonShape}
      data-heading-font={look.headingFont}
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <NextIntlClientProvider locale={locale}>
          <Suspense fallback={null}>
            <NavigationProgress />
          </Suspense>
          <AuthProvider>{children}</AuthProvider>
          <Suspense fallback={null}>
            <AssistantWidgetLoader />
          </Suspense>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
