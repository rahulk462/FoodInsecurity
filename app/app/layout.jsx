import "./globals.css";
import Nav from "@/components/Nav";

export const metadata = {
  title: "Resilient Roots: corn, climate and food insecurity",
  description: "Which US counties face both climate risk to corn and high food insecurity, and which corn genetics hold up under heat and drought.",
};
export const viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        <Nav />
        {children}
      </body>
    </html>
  );
}
