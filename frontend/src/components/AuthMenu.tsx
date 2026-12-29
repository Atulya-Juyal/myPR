"use client";

import { ExternalLink, FolderGit2, LogOut } from "lucide-react";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { RepoPrDrawer } from "@/components/RepoPrDrawer";
import { getGitHubLoginUrl } from "@/lib/api";

function GitHubIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true" className={className}>
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
    </svg>
  );
}

export function AuthMenu() {
  const pathname = usePathname();
  const { status, loading, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  // Hide cleanly when GitHub App auth is not configured on the backend.
  if (loading || !status.enabled) return null;

  if (!status.authenticated || !status.user) {
    const redirectPath = pathname || "/";
    return (
      <div className="flex items-center border-l border-border-subtle">
        <a
          href={getGitHubLoginUrl(redirectPath)}
          className="inline-flex h-full shrink-0 items-center gap-1.5 whitespace-nowrap px-3 py-1.5 text-[12px] font-medium text-ink no-underline transition-colors hover:bg-surface-raised"
        >
          <GitHubIcon className="h-3.5 w-3.5 shrink-0" />
          <span>Sign in</span>
        </a>
      </div>
    );
  }

  return (
    <>
      <div ref={containerRef} className="relative flex items-stretch border-l border-border-subtle">
        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          className="inline-flex h-full shrink-0 cursor-pointer items-center gap-2 whitespace-nowrap px-3 py-1.5 text-[12px] font-medium text-ink transition-colors hover:bg-surface-raised"
        >
          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center border border-border-strong bg-canvas font-mono text-[10px] font-semibold uppercase text-ink">
            {status.user.login.slice(0, 1)}
          </span>
          <span className="hidden font-mono text-[11px] sm:inline">@{status.user.login}</span>
        </button>

        {menuOpen && (
          <div
            role="menu"
            className="absolute top-full right-0 z-30 mt-1 w-52 border border-border-strong bg-surface-raised p-1"
          >
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setMenuOpen(false);
                setDrawerOpen(true);
              }}
              className="flex w-full cursor-pointer items-center gap-2 px-2.5 py-2 text-left text-xs text-ink transition hover:bg-canvas"
            >
              <FolderGit2 className="h-3.5 w-3.5 text-ink-subtle" aria-hidden="true" />
              <span>My repos &amp; PRs</span>
            </button>

            {status.app_install_url && (
              <a
                href={status.app_install_url}
                target="_blank"
                rel="noopener noreferrer"
                role="menuitem"
                onClick={() => setMenuOpen(false)}
                className="flex w-full items-center gap-2 px-2.5 py-2 text-left text-xs text-ink no-underline transition hover:bg-canvas"
              >
                <ExternalLink className="h-3.5 w-3.5 text-ink-subtle" aria-hidden="true" />
                <span>Install GitHub App</span>
              </a>
            )}

            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setMenuOpen(false);
                void logout();
              }}
              className="flex w-full cursor-pointer items-center gap-2 border-t border-border-subtle px-2.5 py-2 text-left text-xs text-sev-critical transition hover:bg-sev-critical-bg/50"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign out</span>
            </button>
          </div>
        )}
      </div>

      <RepoPrDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        appInstallUrl={status.app_install_url}
      />
    </>
  );
}
