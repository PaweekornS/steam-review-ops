"use client";

import { useEffect, useState } from "react";

import { THEME_KEY as KEY } from "@/lib/theme";

type Choice = "system" | "light" | "dark";

const OPTIONS: { value: Choice; label: string; icon: React.ReactNode }[] = [
  {
    value: "light",
    label: "Light",
    icon: (
      <>
        <circle cx="8" cy="8" r="3" />
        <path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1" />
      </>
    ),
  },
  {
    value: "dark",
    label: "Dark",
    icon: <path d="M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7z" />,
  },
  {
    value: "system",
    label: "System",
    icon: (
      <>
        <rect x="2" y="3" width="12" height="8" rx="1.5" />
        <path d="M6 14h4M8 11v3" />
      </>
    ),
  },
];

export function ThemeToggle() {
  const [choice, setChoice] = useState<Choice | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem(KEY);
    // Syncing from localStorage after hydration; the server cannot know the choice.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setChoice(saved === "light" || saved === "dark" ? saved : "system");
  }, []);

  function pick(next: Choice) {
    setChoice(next);
    if (next === "system") {
      localStorage.removeItem(KEY);
      document.documentElement.removeAttribute("data-theme");
    } else {
      localStorage.setItem(KEY, next);
      document.documentElement.setAttribute("data-theme", next);
    }
  }

  return (
    <div role="radiogroup" aria-label="Theme" className="flex rounded-lg border border-line p-0.5">
      {OPTIONS.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={choice === o.value}
          aria-label={o.label}
          title={o.label}
          onClick={() => pick(o.value)}
          className={`grid size-7 place-items-center rounded-md transition-colors duration-150 ${
            choice === o.value ? "bg-raised text-ink" : "text-ink-3 hover:text-ink"
          }`}
        >
          <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            {o.icon}
          </svg>
        </button>
      ))}
    </div>
  );
}
