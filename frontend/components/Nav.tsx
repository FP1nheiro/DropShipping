"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useHealth } from "@/lib/health";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/products", label: "Winning Products" },
  { href: "/markets", label: "Country Intelligence" },
  { href: "/suppliers", label: "Supplier Finder" },
  { href: "/watchlist", label: "Watchlist" },
  { href: "/runs", label: "Runs & Reports" },
  { href: "/settings", label: "Settings / Data Sources" },
];

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");
}

export function Sidebar() {
  const pathname = usePathname() || "/";
  const [open, setOpen] = useState(false);
  const { health } = useHealth();
  return (
    <nav aria-label="Navegação principal" className="border-b border-line bg-surface md:min-h-screen md:w-60 md:shrink-0 md:border-b-0 md:border-r">
      <div className="flex items-center justify-between px-4 py-3 md:block md:py-5">
        <Link href="/" className="block text-fg no-underline hover:no-underline">
          <span className="block text-base font-bold tracking-tight">Global Hunter AI</span>
          <span className="block text-xs muted">inteligência comercial local</span>
        </Link>
        <button
          type="button"
          className="btn btn-sm md:hidden"
          aria-expanded={open}
          aria-controls="main-nav-list"
          onClick={() => setOpen((o) => !o)}
        >
          Menu
        </button>
      </div>
      <ul id="main-nav-list" className={`${open ? "block" : "hidden"} px-2 pb-3 md:block`}>
        {LINKS.map((l) => {
          const active = isActive(pathname, l.href);
          return (
            <li key={l.href}>
              <Link
                href={l.href}
                aria-current={active ? "page" : undefined}
                onClick={() => setOpen(false)}
                className={`block rounded-md px-3 py-2 text-sm no-underline hover:no-underline ${
                  active ? "bg-accent-soft font-semibold text-fg" : "text-muted hover:bg-surface-2 hover:text-fg"
                }`}
              >
                {l.label}
              </Link>
            </li>
          );
        })}
      </ul>
      {health && (
        <p className="hidden px-4 pb-4 text-xs faint md:block">
          API v{health.version} · modo {health.mode === "demo" ? "demo" : "real"} · {health.timezone}
        </p>
      )}
    </nav>
  );
}
