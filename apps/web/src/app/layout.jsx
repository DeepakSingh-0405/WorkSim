import "./globals.css";

export const metadata = {
  title: "WorkSim | Workplace Simulation Platform",
  description: "Practice work, not courses.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className="min-h-dvh antialiased">{children}</body>
    </html>
  );
}
