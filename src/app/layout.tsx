import "@xyflow/react/dist/style.css";
import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Reachability-Guided Decoding Lab",
  description: "Formal reachability control for grammar-constrained generation.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
