import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { LoginForm } from "@/components/auth/LoginForm";
import { Card } from "@/components/ui/Card";
import { getMe } from "@/lib/api-client";

export const metadata = {
  title: "Sign in — hoiho",
};

/**
 * Public route. If the browser already carries a valid session cookie, bounce
 * straight past the form — otherwise render it.
 */
export default async function LoginPage() {
  const cookieHeader = (await cookies()).toString();
  let resolvedTarget: string | null = null;
  if (cookieHeader) {
    try {
      const me = await getMe(cookieHeader);
      resolvedTarget = me.must_change_password ? "/change-password" : "/me";
    } catch {
      // No valid session — fall through to the login form.
    }
  }
  // `redirect()` throws NEXT_REDIRECT; call it OUTSIDE the try/catch above so
  // the catch can't swallow it.
  if (resolvedTarget) redirect(resolvedTarget);

  return (
    <main className="min-h-screen flex items-center justify-center bg-background p-6">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="text-xl font-bold text-primary-container uppercase tracking-widest font-headline">
            hoiho
          </div>
          <p className="mt-2 text-sm text-on-surface-variant">
            Read-only ClickHouse console.
          </p>
        </div>

        <Card surface="low" className="p-8">
          <h1 className="font-headline text-2xl font-bold text-on-surface">Sign in</h1>
          <p className="mt-1 text-sm text-on-surface-variant">
            Use your work email and password.
          </p>
          <div className="mt-6">
            <LoginForm />
          </div>
        </Card>
      </div>
    </main>
  );
}
