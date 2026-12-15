"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeToggle } from "@/components/theme-toggle";

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/models", label: "Models" },
  { href: "/predict", label: "Try a review" },
];

export function Nav() {
  const path = usePathname();
  return (
    <header className="border-b border-line bg-ground">
      <div className="mx-auto flex max-w-[1280px] flex-wrap items-center gap-x-8 gap-y-2 px-6 py-3 sm:h-14 sm:flex-nowrap sm:py-0 md:px-8">
        <Link href="/" className="flex items-center gap-2 text-[15px] font-medium whitespace-nowrap">
          <svg viewBox="0 0 32 32" className="size-5" aria-hidden>
            <path d="M7 9.5A2.5 2.5 0 0 1 9.5 7h13A2.5 2.5 0 0 1 25 9.5v9a2.5 2.5 0 0 1-2.5 2.5H14l-5 4.5V21h.5A2.5 2.5 0 0 1 7 18.5z" fill="currentColor" />
            <rect x="10.5" y="11" width="11" height="3" rx="1.5" fill="var(--color-pos)" />
            <rect x="10.5" y="15.5" width="6" height="3" rx="1.5" fill="var(--color-neg)" />
          </svg>
          Review sentiment
        </Link>
        <nav className="order-last -ml-3 flex w-full gap-1 text-sm whitespace-nowrap sm:order-none sm:ml-0 sm:w-auto">
          {LINKS.map(({ href, label }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`rounded-lg px-3 py-1.5 transition-colors duration-150 ${
                  active ? "bg-raised text-ink" : "text-ink-2 hover:text-ink"
                }`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto">
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
