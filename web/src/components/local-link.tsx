"use client";

import { useSyncExternalStore } from "react";

const LOCAL = ["localhost", "127.0.0.1"];
const subscribe = () => () => {};

/** The operator UIs are never public, so visitors of the deployed site see only the name. */
export function LocalLink({ href, name }: { href: string; name: string }) {
  const local = useSyncExternalStore(subscribe, () => LOCAL.includes(location.hostname), () => false);
  if (!local) return <p className="mt-4 text-xs text-ink-3">{name}</p>;
  return (
    <a href={href} className="mt-4 text-xs text-ink-2 underline underline-offset-2 transition-colors hover:text-ink">
      Open {name}
    </a>
  );
}
