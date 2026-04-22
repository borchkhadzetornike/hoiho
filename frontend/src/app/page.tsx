import Link from "next/link";

import { AppShell } from "@/components/shell/AppShell";
import { Card } from "@/components/ui/Card";

export default function Home() {
  return (
    <AppShell currentPath="/" userName={null}>
      <div className="mx-auto max-w-2xl">
        <h1 className="font-headline text-4xl font-bold text-primary tracking-tight">
          hoiho
        </h1>
        <p className="mt-2 text-on-surface-variant">
          Read-only ClickHouse console. Slice 1 shipped the design foundation; slice 2 brings
          login. The fleet dashboard, cluster detail, and node detail arrive in slices 6–8.
        </p>
        <Card className="mt-10 p-6">
          <h2 className="font-headline text-lg font-bold text-on-surface">Design system</h2>
          <p className="mt-1 text-sm text-on-surface-variant">
            Tokens, typography, primitives, and the shell — all on one page.
          </p>
          <div className="mt-4">
            <Link
              href="/design-system"
              className="inline-flex items-center justify-center h-10 px-4 text-sm rounded-md bg-primary-container text-on-primary-container font-bold hover:brightness-110 active:scale-[0.98] transition-all"
            >
              Open the gallery
            </Link>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
