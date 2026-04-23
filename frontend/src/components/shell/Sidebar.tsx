"use client";

import { usePathname } from "next/navigation";

import { NavItem } from "@/components/shell/NavItem";
import { cn } from "@/lib/cn";

export interface SidebarProps {
  className?: string;
}

interface NavSpec {
  href: string;
  icon: string;
  label: string;
  /** Slice that ships this destination. Items beyond v1 render as "Coming soon". */
  status: "shipped" | "soon";
}

/**
 * Sidebar nav. Client Component so it can use `usePathname` for the
 * active-highlight — Next 16 Server-Component layouts don't natively
 * know the request path, and the slice-1 server-side version was stuck
 * on `/` everywhere (v2-backlog-promoted bug, fixed in polish-1).
 *
 * "Coming soon" items stay visible — visual rhythm matters; they render
 * via NavItem's `disabled` mode (non-interactive `<div>` + Soon chip).
 * Profile / Settings are owned by the top-bar avatar menu now, not the
 * sidebar — Help / Docs removed entirely (empty SOON promises).
 */
export function Sidebar({ className }: SidebarProps) {
  const pathname = usePathname();

  const items: NavSpec[] = [
    { href: "/fleet", icon: "dashboard", label: "Fleet", status: "shipped" },
    { href: "/clusters", icon: "dns", label: "Clusters", status: "shipped" },
    { href: "/queries", icon: "history", label: "History", status: "shipped" },
    { href: "/users", icon: "security", label: "Users", status: "soon" },
    { href: "/dictionary", icon: "book", label: "Dictionary", status: "soon" },
    { href: "/metrics", icon: "bar_chart", label: "Metrics", status: "soon" },
  ];

  return (
    <aside
      className={cn(
        "h-screen w-64 fixed left-0 top-0 flex flex-col py-8 z-40",
        "bg-background",
        className,
      )}
    >
      <div className="px-6 mb-10">
        <div className="text-lg font-black text-on-surface font-headline">hoiho</div>
        <div className="text-xs text-on-surface-variant/50 uppercase tracking-widest mt-1">
          ClickHouse console
        </div>
      </div>

      <nav className="flex flex-col gap-1 px-3">
        {items.map((item) =>
          item.status === "soon" ? (
            <NavItem
              key={item.href}
              href={item.href}
              icon={item.icon}
              label={item.label}
              disabled
            />
          ) : (
            <NavItem
              key={item.href}
              href={item.href}
              icon={item.icon}
              label={item.label}
              active={isActive(pathname, item.href)}
            />
          ),
        )}
      </nav>
    </aside>
  );
}

/**
 * Active iff the current path equals the nav href exactly OR is a
 * deeper child route. Special-cases `/` as exact-only so it doesn't
 * swallow every route.
 */
function isActive(pathname: string | null, href: string): boolean {
  if (!pathname) return false;
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}
