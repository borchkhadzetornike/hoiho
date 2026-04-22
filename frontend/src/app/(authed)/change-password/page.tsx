import { redirect } from "next/navigation";

import { ChangePasswordForm } from "@/components/auth/ChangePasswordForm";
import { Card } from "@/components/ui/Card";
import { resolveUser } from "@/lib/auth-server";

export const metadata = {
  title: "Change password — hoiho",
};

export default async function ChangePasswordPage() {
  const me = await resolveUser();
  if (!me) redirect("/login");

  const forced = me.must_change_password;

  return (
    <div className="mx-auto max-w-md">
      <h1 className="font-headline text-3xl font-bold text-on-surface tracking-tight">
        {forced ? "Set a new password" : "Change password"}
      </h1>
      <p className="mt-2 text-on-surface-variant">
        {forced
          ? "You were signed in with a temporary password. Choose a new one before continuing."
          : "Update your password. The old one won't work afterwards."}
      </p>

      <Card surface="low" className="mt-8 p-6">
        <ChangePasswordForm forced={forced} />
      </Card>
    </div>
  );
}
