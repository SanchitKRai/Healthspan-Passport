import "./globals.css";
import type { Metadata } from "next";
import "@fontsource-variable/inter";

export const metadata: Metadata = {
  title: "Healthspan Passport - Biomarker Extraction",
  description: "Extract structured clinical biomarkers from blood test reports",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="font-sans">{children}</body>
    </html>
  );
}
