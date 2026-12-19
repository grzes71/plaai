import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PLAAI – audyt legislacyjny",
  description: "Wykrywanie potencjalnych niespójności w polskim prawie",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pl">
      <body>{children}</body>
    </html>
  );
}
