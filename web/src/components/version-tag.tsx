/** The product's signature: a mono version tag, with a live dot on the champion. */
export function VersionTag({ version, champion }: { version: string; champion?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md border border-line bg-raised px-1.5 py-0.5 font-mono text-xs text-ink">
      {champion && <span className="size-1.5 rounded-full bg-ink" aria-hidden />}v{version}
      {champion && <span className="sr-only"> (champion)</span>}
    </span>
  );
}
