"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  ["/", "National map"], ["/nj/", "New Jersey"], ["/hybrids/", "Hybrid explorer"],
  ["/genome/", "Genome view"], ["/story/", "Story"], ["/methods/", "Methods & limits"],
];

export default function Nav() {
  const path = usePathname();
  return (
    <nav className="nav">
      <Link className="brand" href="/">Resilient Roots</Link>
      {LINKS.map(([href, label]) => (
        <Link key={href} href={href} className={"link" + (path === href ? " active" : "")}>{label}</Link>
      ))}
    </nav>
  );
}
