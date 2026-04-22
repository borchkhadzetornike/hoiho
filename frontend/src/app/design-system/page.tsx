import { AppShell } from "@/components/shell/AppShell";
import { Avatar } from "@/components/ui/Avatar";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { FormField } from "@/components/ui/FormField";
import { Input } from "@/components/ui/Input";
import { Label } from "@/components/ui/Label";
import { Spinner } from "@/components/ui/Spinner";
import { StatusDot } from "@/components/ui/StatusDot";
import { Textarea } from "@/components/ui/Textarea";
import { Icon } from "@/lib/icon";

const colorTokens: ReadonlyArray<{
  name: string;
  cssVar: string;
  utility: string;
  swatchClass: string;
}> = [
  { name: "background", cssVar: "--background", utility: "bg-background", swatchClass: "bg-background" },
  { name: "surface-container-lowest", cssVar: "--surface-container-lowest", utility: "bg-surface-container-lowest", swatchClass: "bg-surface-container-lowest" },
  { name: "surface-container-low", cssVar: "--surface-container-low", utility: "bg-surface-container-low", swatchClass: "bg-surface-container-low" },
  { name: "surface-container", cssVar: "--surface-container", utility: "bg-surface-container", swatchClass: "bg-surface-container" },
  { name: "surface-container-high", cssVar: "--surface-container-high", utility: "bg-surface-container-high", swatchClass: "bg-surface-container-high" },
  { name: "surface-container-highest", cssVar: "--surface-container-highest", utility: "bg-surface-container-highest", swatchClass: "bg-surface-container-highest" },
  { name: "primary", cssVar: "--primary", utility: "bg-primary", swatchClass: "bg-primary" },
  { name: "primary-container", cssVar: "--primary-container", utility: "bg-primary-container", swatchClass: "bg-primary-container" },
  { name: "secondary-container", cssVar: "--secondary-container", utility: "bg-secondary-container", swatchClass: "bg-secondary-container" },
  { name: "tertiary-container", cssVar: "--tertiary-container", utility: "bg-tertiary-container", swatchClass: "bg-tertiary-container" },
  { name: "error", cssVar: "--error", utility: "bg-error", swatchClass: "bg-error" },
  { name: "error-container", cssVar: "--error-container", utility: "bg-error-container", swatchClass: "bg-error-container" },
  { name: "on-surface", cssVar: "--on-surface", utility: "text-on-surface", swatchClass: "bg-on-surface" },
  { name: "on-surface-variant", cssVar: "--on-surface-variant", utility: "text-on-surface-variant", swatchClass: "bg-on-surface-variant" },
  { name: "outline", cssVar: "--outline", utility: "text-outline", swatchClass: "bg-outline" },
  { name: "outline-variant", cssVar: "--outline-variant", utility: "text-outline-variant", swatchClass: "bg-outline-variant" },
  { name: "status-ok", cssVar: "--status-ok", utility: "bg-status-ok", swatchClass: "bg-status-ok" },
  { name: "status-warn", cssVar: "--status-warn", utility: "bg-status-warn", swatchClass: "bg-status-warn" },
];

const radiusTokens = [
  { name: "xs", value: "0.125rem" },
  { name: "sm", value: "0.25rem" },
  { name: "md", value: "0.375rem" },
  { name: "lg", value: "0.5rem" },
  { name: "xl", value: "0.75rem" },
  { name: "full", value: "9999px" },
] as const;

export default function DesignSystemPage() {
  return (
    <AppShell currentPath="/design-system" userName="Preview">
      <div className="mx-auto max-w-5xl space-y-16">
        <header>
          <h1 className="font-headline text-4xl font-bold text-primary tracking-tight">
            Design system
          </h1>
          <p className="mt-2 max-w-xl text-on-surface-variant font-body">
            Kinetic Precision — tokens, typography, primitives, and shell components.
            Tokens come from <code className="font-mono">src/styles/tokens.css</code>;
            components from <code className="font-mono">src/components/ui/</code>.
          </p>
        </header>

        <Section title="Colour tokens">
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
            {colorTokens.map((t) => (
              <div key={t.cssVar} className="flex items-center gap-4">
                <div
                  className={`h-12 w-12 rounded-md shrink-0 ${t.swatchClass}`}
                  aria-hidden
                />
                <div className="font-mono text-xs leading-snug">
                  <div className="text-on-surface font-bold">{t.name}</div>
                  <div className="text-on-surface-variant">{t.cssVar}</div>
                  <div className="text-on-surface-variant/70">{t.utility}</div>
                </div>
              </div>
            ))}
          </div>
        </Section>

        <Section title="Typography">
          <div className="space-y-4">
            <div>
              <p className="text-xs text-on-surface-variant mb-1 font-mono">font-headline (Space Grotesk)</p>
              <h1 className="font-headline text-5xl font-bold">The quick brown fox</h1>
              <h2 className="font-headline text-2xl font-bold mt-2">Section heading</h2>
            </div>
            <div>
              <p className="text-xs text-on-surface-variant mb-1 font-mono">font-body (Inter)</p>
              <p className="text-base">Body text at text-base. The quick brown fox jumps over the lazy dog.</p>
              <p className="text-sm mt-1 text-on-surface-variant">Secondary at text-sm.</p>
              <p className="text-xs mt-1 text-on-surface-variant/70">Meta at text-xs.</p>
            </div>
            <div>
              <p className="text-xs text-on-surface-variant mb-1 font-mono">font-mono (system)</p>
              <code className="font-mono">SELECT count() FROM demo.events</code>
            </div>
          </div>
        </Section>

        <Section title="Radius">
          <div className="flex flex-wrap gap-4">
            {radiusTokens.map((r) => (
              <div key={r.name} className="flex flex-col items-center gap-2">
                <div
                  className="h-16 w-16 bg-primary-container"
                  style={{ borderRadius: `var(--radius-${r.name})` }}
                  aria-hidden
                />
                <div className="text-xs font-mono">{r.name}</div>
                <div className="text-xs text-on-surface-variant">{r.value}</div>
              </div>
            ))}
          </div>
        </Section>

        <Section title="Buttons">
          <div className="flex flex-wrap gap-4">
            <Button variant="primary">Primary action</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="destructive">Destructive</Button>
            <Button variant="icon" aria-label="More">
              <Icon name="more_vert" />
            </Button>
            <Button variant="primary" disabled>
              Disabled
            </Button>
            <Button variant="primary" size="sm">
              Small
            </Button>
            <Button variant="primary" size="lg">
              Large
            </Button>
          </div>
        </Section>

        <Section title="Inputs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-2xl">
            <FormField label="Email" hint="Your work email address.">
              {(p) => <Input {...p} type="email" placeholder="you@example.com" />}
            </FormField>
            <FormField label="Password" error="At least 12 characters.">
              {(p) => <Input {...p} type="password" placeholder="••••••••••••" />}
            </FormField>
            <FormField label="Notes" optional hint="Optional operator notes for this cluster.">
              {(p) => <Textarea {...p} placeholder="..." rows={3} />}
            </FormField>
            <div>
              <Label variant="emphasized">Emphasised label</Label>
              <p className="text-sm text-on-surface-variant mt-1">
                Used on tables and meta rows. Uppercase, wide tracking.
              </p>
            </div>
          </div>
        </Section>

        <Section title="Badges, chips, status">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge tone="neutral">neutral</Badge>
              <Badge tone="primary">primary</Badge>
              <Badge tone="secondary">secondary</Badge>
              <Badge tone="tertiary">tertiary</Badge>
              <Badge tone="error">error</Badge>
              <Badge tone="ok">ok</Badge>
              <Badge tone="warn">warn</Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              <Chip active>active</Chip>
              <Chip>inactive</Chip>
              <Chip muted>muted (soon)</Chip>
            </div>
            <div className="flex flex-wrap items-center gap-6">
              <span className="inline-flex items-center gap-2 text-sm">
                <StatusDot tone="ok" label="Online" /> online
              </span>
              <span className="inline-flex items-center gap-2 text-sm">
                <StatusDot tone="warn" label="Rebalancing" /> rebalancing
              </span>
              <span className="inline-flex items-center gap-2 text-sm">
                <StatusDot tone="error" label="Down" /> down
              </span>
              <span className="inline-flex items-center gap-2 text-sm">
                <StatusDot tone="primary" label="Live" pulse /> live
              </span>
              <span className="inline-flex items-center gap-2 text-sm">
                <StatusDot tone="muted" label="Unknown" /> unknown
              </span>
            </div>
          </div>
        </Section>

        <Section title="Cards (surface tiers)">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {(["lowest", "low", "default", "high", "highest"] as const).map((s) => (
              <Card key={s} surface={s} className="p-6">
                <div className="text-xs uppercase tracking-widest text-on-surface-variant">
                  surface: {s}
                </div>
                <div className="mt-2 font-headline text-xl">Card</div>
                <p className="mt-1 text-sm text-on-surface-variant">
                  Tonal layering, no borders.
                </p>
              </Card>
            ))}
            <Card surface="glass" className="p-6">
              <div className="text-xs uppercase tracking-widest text-on-surface-variant">
                surface: glass
              </div>
              <div className="mt-2 font-headline text-xl text-primary-container">Glass</div>
              <p className="mt-1 text-sm text-on-surface-variant">
                Floating / overlay layer.
              </p>
            </Card>
          </div>
        </Section>

        <Section title="Avatars and icons">
          <div className="flex flex-wrap items-center gap-6">
            <Avatar name="Tornike Borchkhadze" size="sm" />
            <Avatar name="Admin Root" size="md" />
            <Avatar name="Data Scientist Alpha" size="lg" />
            <Icon name="dns" className="text-2xl text-primary-container" label="Clusters" />
            <Icon name="security" className="text-2xl text-primary-container" label="Security" />
            <Icon name="terminal" className="text-2xl text-on-surface-variant" label="Queries" />
            <Spinner size="md" />
          </div>
        </Section>
      </div>
    </AppShell>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="font-headline text-xl font-bold text-on-surface mb-6 border-b border-outline-variant/20 pb-2">
        {title}
      </h2>
      {children}
    </section>
  );
}
