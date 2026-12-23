import type { Metadata } from "next";
import "leaflet/dist/leaflet.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Pollution Intelligence — Location-Based PM2.5 Estimation & Forecasting",
  description:
    "We don't just tell users what the pollution is. We predict where it is heading. Real-time PM2.5 estimation and 30–60 minute ML forecasting.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="font-sans antialiased bg-[#060b16] text-slate-100 selection:bg-cyan-500/30 selection:text-cyan-100 min-h-screen">
        {children}
      </body>
    </html>
  );
}
