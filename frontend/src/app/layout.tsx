import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "สายใย (SaiYai) by Klongchu",
  description: "สายใยครอบครัว ที่คุยกันได้เสมอ — Video Call AI พ่อแม่ที่เข้าใจความทรงจำครอบครัว",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="th" className="scroll-smooth">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Thai:wght@400;500;600;700&family=Noto+Serif+Thai:wght@400;500;600;700&display=swap"
        />
      </head>
      <body className="min-h-[100dvh] bg-[var(--bg-cream)] text-[var(--ink-charcoal)] antialiased selection:bg-[#e8c690]/45 selection:text-[#221b15]">
        {children}
      </body>
    </html>
  );
}
