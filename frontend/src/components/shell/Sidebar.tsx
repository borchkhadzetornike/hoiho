import { NavItem } from "@/components/shell/NavItem";
import { cn } from "@/lib/cn";

export interface SidebarProps {
  /** Path of the current page; used to highlight the active nav item. */
  currentPath?: string;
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
 * Sidebar nav. Active state is matched by exact-prefix on `currentPath`; we keep
 * "Coming soon" items visible (per slice-0 user decision) so the visual rhythm
 * of the design system isn't suddenly truncated. They render via NavItem's
 * `disabled` mode — no hover, no cursor pointer, "Soon" chip on the right.
 */
export function Sidebar({ currentPath = "/", className }: SidebarProps) {
  const items: NavSpec[] = [
    { href: "/fleet", icon: "dashboard", label: "Fleet", status: "shipped" },
    { href: "/clusters", icon: "dns", label: "Clusters", status: "shipped" },
    { href: "/queries", icon: "history", label: "History", status: "shipped" },
    { href: "/me", icon: "person", label: "Profile", status: "shipped" },
    { href: "/users", icon: "security", label: "Users", status: "soon" },
    { href: "/dictionary", icon: "book", label: "Dictionary", status: "soon" },
    { href: "/metrics", icon: "bar_chart", label: "Metrics", status: "soon" },
    { href: "/settings", icon: "settings", label: "Settings", status: "soon" },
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
              active={
                item.href === "/"
                  ? currentPath === "/"
                  : currentPath.startsWith(item.href)
              }
            />
          ),
        )}
      </nav>

      <div className="mt-auto px-3 pt-6 border-t border-outline-variant/20 flex flex-col gap-1">
        <NavItem href="/help" icon="help_outline" label="Help" disabled />
        <NavItem href="/docs" icon="description" label="Docs" disabled />
      </div>
    </aside>
  );
}
