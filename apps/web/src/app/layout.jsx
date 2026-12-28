import { LenisProvider } from "../components/LenisProvider";
import "./globals.css";

export const metadata = {
  title: "WorkSim | Workplace Simulation Platform",
  description: "Practice work, not courses.",
};

export const viewport = {
  colorScheme: "dark",
  themeColor: "#000000",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-dvh bg-black text-white antialiased">
        <LenisProvider>{children}</LenisProvider>
      </body>
    </html>
  );
}
