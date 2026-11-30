"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";

const NAV = [
  { href: "/search", label: "Search" },
  { href: "/benchmark", label: "Benchmark" },
  { href: "/agent", label: "Agent" },
];

export function SiteHeader() {
  const pathname = usePathname();
  return (
    <header className="glass-panel sticky top-0 z-30 rounded-none! border-x-0! border-t-0! [animation:none]!">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <span
            aria-hidden
            className="grid size-7 place-items-center rounded-full glass-primary text-[13px] font-bold"
          >
            AS
          </span>
          AgentShelf
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          {NAV.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              className={cn(
                "rounded-md px-3 py-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                pathname?.startsWith(n.href) && "glass-primary rounded-full font-medium",
              )}
            >
              {n.label}
            </Link>
          ))}
        </nav>
        <span className="ml-auto hidden text-xs text-muted-foreground md:block">EN · 普通话 · 粵語 · code-mixed</span>
      </div>
    </header>
  );
}
