"use client";

import { BellRing, Plus, Send, Trash2, Unlink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { useAuth } from "@/components/auth-context";
import { UpgradeNotice } from "@/components/plan-bits";
import { ErrorBanner, Field, PageHeader, Section, Select, Toggle } from "@/components/ui-bits";
import { VENUE_OPTIONS, type VenueCode } from "@/components/venue-context";
import { apiFetch } from "@/lib/api";
import { utcDateTime } from "@/lib/format";
import { postJson } from "@/lib/paper";
import { usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

type RuleIn = {
  name: string;
  enabled: boolean;
  venue_code: VenueCode;
  asset: "ALL" | "BTC" | "ETH" | "XAUT";
  option_type: "ALL" | "C" | "P";
  min_roi_pct: number;
  min_net_usdt: number;
  min_qty: number;
  min_live_s: number;
  max_days: number | null;
  cooldown_min: number;
};
type Rule = RuleIn & { id: number; created_at: string; last_fired_at: string | null };
type AlertEvent = {
  id: number;
  rule_id: number;
  rule_name: string | null;
  fired_at: string;
  pair_key: string;
  direction: string;
  roi_pct: number | null;
  net_usdt: number | null;
  message: string;
  channel: "telegram" | "in_app";
  delivered: boolean;
  error: string | null;
};
type AlertsOut = {
  rules: Rule[];
  events: AlertEvent[];
  telegram: { enabled: boolean; linked: boolean; bot_username: string | null; link_url: string | null };
  can_use: boolean;
  max_rules: number;
};

const EMPTY: RuleIn = {
  name: "",
  enabled: true,
  venue_code: "coinswitch",
  asset: "ALL",
  option_type: "ALL",
  min_roi_pct: 1,
  min_net_usdt: 0,
  min_qty: 0,
  min_live_s: 0,
  max_days: null,
  cooldown_min: 30,
};

async function send(path: string, method: "PUT" | "DELETE", body?: unknown) {
  const res = await apiFetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const b = await res.json();
      if (typeof b?.detail === "string") detail = b.detail;
    } catch {
      /* empty */
    }
    throw new Error(detail);
  }
}

/** Plain-text preview of a Telegram HTML message. */
function plain(html: string) {
  return html.replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
}

function NumField({ id, label, value, onChange, step = "any", hint }: { id: string; label: string; value: number | null; onChange: (v: number | null) => void; step?: string; hint?: string }) {
  return (
    <Field label={label} htmlFor={id}>
      <input
        id={id}
        type="number"
        min={0}
        step={step}
        className="control h-9"
        value={value ?? ""}
        placeholder={hint}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
      />
    </Field>
  );
}

function RuleForm({ initial, onSave, onCancel }: { initial: RuleIn; onSave: (r: RuleIn) => Promise<void>; onCancel?: () => void }) {
  const [r, setR] = useState<RuleIn>(initial);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const set = <K extends keyof RuleIn>(k: K, v: RuleIn[K]) => setR((x) => ({ ...x, [k]: v }));

  return (
    <form
      className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setErr(null);
        try {
          await onSave({ ...r, name: r.name.trim() || "My alert" });
          if (!onCancel) setR(EMPTY);
        } catch (ex) {
          setErr(ex instanceof Error ? ex.message : String(ex));
        } finally {
          setBusy(false);
        }
      }}
    >
      <Field label="Name" htmlFor="rule-name">
        <input id="rule-name" className="control h-9" maxLength={80} value={r.name} placeholder="e.g. BTC puts above 2%" onChange={(e) => set("name", e.target.value)} />
      </Field>
      <Field label="Compare Delta with" htmlFor="rule-venue">
        <Select id="rule-venue" value={r.venue_code} onChange={(v) => set("venue_code", v)} options={VENUE_OPTIONS.map((v) => ({ value: v.code, label: v.name }))} />
      </Field>
      <Field label="Asset" htmlFor="rule-asset">
        <Select
        id="rule-asset"
       
        value={r.asset}
        onChange={(v) => set("asset", v)}
        options={[
          { value: "ALL", label: "All assets" },
          { value: "BTC", label: "BTC" },
          { value: "ETH", label: "ETH" },
          { value: "XAUT", label: "XAUT" },
        ]}
      />
      </Field>
      <Field label="Calls / puts" htmlFor="rule-type">
        <Select
        id="rule-type"
       
        value={r.option_type}
        onChange={(v) => set("option_type", v)}
        options={[
          { value: "ALL", label: "Both" },
          { value: "C", label: "Calls" },
          { value: "P", label: "Puts" },
        ]}
      />
      </Field>
      <NumField id="rule-roi" label="Min return on capital %" value={r.min_roi_pct} onChange={(v) => set("min_roi_pct", v ?? 0)} />
      <NumField id="rule-net" label="Min net profit at size (USDT)" value={r.min_net_usdt} onChange={(v) => set("min_net_usdt", v ?? 0)} />
      <NumField id="rule-qty" label="Min executable size (units)" value={r.min_qty} onChange={(v) => set("min_qty", v ?? 0)} />
      <NumField id="rule-live" label="Live for at least (seconds)" value={r.min_live_s} step="1" onChange={(v) => set("min_live_s", Math.round(v ?? 0))} />
      <NumField id="rule-days" label="Expiry within (days)" value={r.max_days} step="1" hint="any" onChange={(v) => set("max_days", v === null ? null : Math.round(v))} />
      <NumField id="rule-cool" label="Don't repeat within (minutes)" value={r.cooldown_min} step="1" onChange={(v) => set("cooldown_min", Math.max(1, Math.round(v ?? 30)))} />
      <div className="flex items-end">
        <Toggle label="Enabled" checked={r.enabled} onChange={(v) => set("enabled", v)} />
      </div>
      <div className="flex items-end gap-2">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {onCancel ? "Save" : <><Plus aria-hidden /> Add alert</>}
        </button>
        {onCancel && (
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
      {err && (
        <p role="alert" className="text-loss text-sm sm:col-span-2 lg:col-span-4">
          {err}
        </p>
      )}
    </form>
  );
}

function describe(r: Rule) {
  const venue = VENUE_OPTIONS.find((v) => v.code === r.venue_code)?.name ?? r.venue_code;
  const parts = [
    `${r.asset === "ALL" ? "All assets" : r.asset}${r.option_type === "ALL" ? "" : r.option_type === "C" ? " calls" : " puts"}`,
    `Delta vs ${venue}`,
    `return ≥ ${r.min_roi_pct}%`,
  ];
  if (r.min_net_usdt > 0) parts.push(`net ≥ ${r.min_net_usdt} USDT`);
  if (r.min_qty > 0) parts.push(`size ≥ ${r.min_qty}`);
  if (r.min_live_s > 0) parts.push(`live ≥ ${r.min_live_s}s`);
  if (r.max_days !== null) parts.push(`≤ ${r.max_days} days`);
  parts.push(`repeat after ${r.cooldown_min} min`);
  return parts.join(" · ");
}

export default function AlertsPage() {
  const { me, loading } = useAuth();
  const [tick, setTick] = useState(0);
  const poll = usePoll<AlertsOut>(me?.user ? `/api/v1/alerts?t=${tick}` : null, 15_000);
  const [editing, setEditing] = useState<number | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const reload = () => setTick((t) => t + 1);
  const data = poll.data;

  async function act(fn: () => Promise<unknown>) {
    setActionErr(null);
    try {
      await fn();
      reload();
    } catch (e) {
      setActionErr(e instanceof Error ? e.message : String(e));
    }
  }

  const header = (
    <PageHeader
      title="Alerts"
      subtitle="Get a Telegram message when a Cross Scanner opportunity matches your filters. Alerts use the scanner's own numbers: executable prices, all fees and return on capital."
      icon={BellRing}
      help={{
        id: "alerts",
        steps: [
          <>Link Telegram once: press <b>Link Telegram</b> and tap <b>Start</b> in the bot chat.</>,
          <>Add a rule: pick the exchange pair, asset and the minimum return on capital you care about.</>,
          <>After every scan (about 10 s) each rule is checked. The same opportunity is not repeated until the cooldown has passed, and each rule sends at most 3 alerts per scan and 20 per hour.</>,
          <>Every alert also appears in the history below, even without Telegram.</>,
        ],
        tip: <>Alerts describe what the scanner sees; prices can move before you act. Nothing is ever traded for you.</>,
      }}
    />
  );

  if (loading) return header;
  if (!me?.user) {
    return (
      <>
        {header}
        <p className="text-muted-foreground text-sm">
          <Link className="text-brand hover:underline" href="/login?next=/alerts">Log in</Link> to set up alerts. Alerts are part of the Elite plan.
        </p>
      </>
    );
  }

  return (
    <>
      {header}
      <ErrorBanner error={poll.error ?? actionErr} />
      {data && !data.can_use && <UpgradeNotice raw="upgrade_required:elite: Telegram alerts are part of the Elite plan" />}

      {data && (
        <div className="grid gap-4">
          <Section title="Telegram" bodyClassName="p-4" icon={Send}>
            {!data.telegram.enabled ? (
              <p className="text-muted-foreground text-sm">Telegram is not set up on this server yet. Alerts still appear in the history below.</p>
            ) : data.telegram.linked ? (
              <div className="flex flex-wrap items-center gap-3 text-sm">
                <span className="text-profit font-medium">Linked{data.telegram.bot_username ? ` to @${data.telegram.bot_username}` : ""}.</span>
                <button type="button" className="btn btn-secondary" onClick={() => act(() => postJson("/api/v1/alerts/telegram/test"))}>
                  <Send aria-hidden /> Send test message
                </button>
                <button type="button" className="btn btn-ghost" onClick={() => act(() => postJson("/api/v1/alerts/telegram/unlink"))}>
                  <Unlink aria-hidden /> Unlink
                </button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-3 text-sm">
                {data.telegram.link_url ? (
                  <a className="btn btn-primary" href={data.telegram.link_url} target="_blank" rel="noopener noreferrer">
                    <Send aria-hidden /> Link Telegram
                  </a>
                ) : (
                  <span className="text-muted-foreground">The bot is not reachable right now; try again in a minute.</span>
                )}
                <span className="text-muted-foreground">Opens the bot; tap Start. This page updates by itself once linked.</span>
              </div>
            )}
          </Section>

          {data.can_use && (
            <Section title="New alert" description={`${data.rules.length} of ${data.max_rules} rules used`} bodyClassName="p-4" icon={Plus}>
              <RuleForm initial={EMPTY} onSave={(r) => postJson("/api/v1/alerts/rules", r).then(reload)} />
            </Section>
          )}

          <Section title="Your alerts" bodyClassName="divide-y">
            {data.rules.length === 0 ? (
              <p className="text-muted-foreground p-4 text-sm">No alert rules yet.</p>
            ) : (
              data.rules.map((r) => (
                <div key={r.id} className="p-4">
                  {editing === r.id ? (
                    <RuleForm
                      initial={r}
                      onCancel={() => setEditing(null)}
                      onSave={async (body) => {
                        await send(`/api/v1/alerts/rules/${r.id}`, "PUT", body);
                        setEditing(null);
                        reload();
                      }}
                    />
                  ) : (
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="min-w-0 flex-1">
                        <div className={cn("font-medium", !r.enabled && "text-muted-foreground line-through")}>{r.name}</div>
                        <div className="text-muted-foreground text-xs">{describe(r)}</div>
                        <div className="text-muted-foreground text-xs">Last alert: {r.last_fired_at ? utcDateTime(r.last_fired_at) : "never"}</div>
                      </div>
                      {data.can_use && (
                        <button type="button" className="btn btn-secondary" onClick={() => setEditing(r.id)}>
                          Edit
                        </button>
                      )}
                      <button type="button" className="btn btn-ghost" aria-label={`Delete ${r.name}`} onClick={() => act(() => send(`/api/v1/alerts/rules/${r.id}`, "DELETE"))}>
                        <Trash2 aria-hidden />
                      </button>
                    </div>
                  )}
                </div>
              ))
            )}
          </Section>

          <Section title="Recent alerts" description="Newest first, last 50" bodyClassName="divide-y">
            {data.events.length === 0 ? (
              <p className="text-muted-foreground p-4 text-sm">Nothing yet. Alerts appear here as soon as a rule matches.</p>
            ) : (
              data.events.map((e) => (
                <div key={e.id} className="p-4 text-sm">
                  <div className="text-muted-foreground flex flex-wrap gap-x-3 text-xs">
                    <span>{utcDateTime(e.fired_at)}</span>
                    <span>{e.channel === "telegram" ? (e.delivered ? "Sent to Telegram" : `Telegram failed: ${e.error ?? "unknown"}`) : "In app"}</span>
                  </div>
                  <pre className="mt-1 font-sans text-sm whitespace-pre-wrap">{plain(e.message)}</pre>
                </div>
              ))
            )}
          </Section>
        </div>
      )}
    </>
  );
}
