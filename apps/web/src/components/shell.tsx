"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useSyncExternalStore } from "react";
import { signOut, useProfile } from "@/lib/api";

const links = [
  { href: "/chat", label: "Chat" },
  { href: "/desk", label: "Desk" },
  { href: "/evals", label: "Evals" },
  { href: "/demo", label: "Demo" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const name = useProfile()?.full_name ?? null;
  const dark = useSyncExternalStore(
    (callback) => {
      window.addEventListener("resolvedesk-theme", callback);
      return () => window.removeEventListener("resolvedesk-theme", callback);
    },
    () => document.documentElement.classList.contains("dark"),
    () => false,
  );

  function toggleTheme() {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("resolvedesk.theme", next ? "dark" : "light");
    window.dispatchEvent(new Event("resolvedesk-theme"));
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-card">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3">
          <Link href="/chat" className="font-display text-xl tracking-tight">
            ResolveDesk
          </Link>
          <nav className="flex flex-1 gap-1 text-sm">
            {links.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className={`rounded-full px-3 py-1 ${pathname.startsWith(link.href) ? "bg-accent text-accent-foreground" : "hover:bg-background"}`}
              >
                {link.label}
              </Link>
            ))}
          </nav>
          <button type="button" className="text-sm text-muted" onClick={toggleTheme}>
            {dark ? "Light" : "Dark"}
          </button>
          {name ? (
            <button
              type="button"
              className="text-sm"
              onClick={() => {
                signOut();
                router.push("/chat");
              }}
            >
              {name} · sign out
            </button>
          ) : null}
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  );
}
