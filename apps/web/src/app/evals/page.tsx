"use client";

import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, useProfile } from "@/lib/api";

type Metrics = {
  cases?: number;
  correct_action?: number | null;
  policy_violations_executed?: number;
  unsupported_claims?: number;
  latency_ms_p50?: number | null;
  latency_ms_p95?: number | null;
  estimated_cost_usd?: number | null;
  cost_source?: string;
};

type Failure = {
  case_id: string;
  message?: string;
  language: string;
  final_action: string;
  expected_actions: string[];
  reply?: string;
  latency_ms?: number;
  correct_action: boolean;
};

type Report = {
  status?: string;
  split?: string;
  live_provider?: string;
  provider?: string;
  model?: string;
  baselines?: Record<string, { metrics: Metrics & { accuracy_by_language?: Record<string, number | null> }; rows?: Failure[] }>;
};

function FailedCases({ rows }: { rows: Failure[] }) {
  const failed = rows.filter((row) => !row.correct_action);
  if (rows.length === 0) return null;
  return (
    <section>
      <h2 className="font-display text-2xl">Failed cases</h2>
      <p className="mt-1 text-sm text-muted">
        {failed.length === 0 ? "The full agent matched every labelled action in this report." : `${failed.length} full-agent cases missed the labelled action.`}
      </p>
      <ul className="mt-3 space-y-3">
        {failed.map((row) => (
          <li key={row.case_id} className="rounded-3xl border border-line bg-card p-4">
            <p className="text-sm text-muted">
              {row.case_id} · {row.language} · {row.latency_ms} ms
            </p>
            {row.message ? <p className="mt-2">{row.message}</p> : null}
            <p className="mt-2 text-sm">
              Got {row.final_action.replaceAll("_", " ")}. Labelled {row.expected_actions.map((action) => action.replaceAll("_", " ")).join(" or ")}.
            </p>
            {row.reply ? <p className="mt-2 text-sm text-muted">{row.reply}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function EvalsPage() {
  const who = useProfile();
  const report = useQuery({
    queryKey: ["eval-report"],
    queryFn: () => api<Report>("/evals/report"),
  });

  const rows = Object.entries(report.data?.baselines ?? {}).map(([name, value]) => ({
    baseline: name,
    accuracy: Math.round(((value.metrics.correct_action ?? 0) as number) * 100),
  }));

  return (
    <section>
      <h1 className="font-display text-3xl">Evals</h1>
      <p className="mt-2 max-w-2xl text-muted">
        Scores come from the latest saved run. A live model is marked not run unless a key was configured. Cost is unknown
        when token prices are unset.
      </p>
      {report.isLoading ? <p className="mt-6">Loading the report…</p> : null}
      {report.isError ? <p className="mt-6 text-danger">The report could not be loaded.</p> : null}
      {report.data?.status === "not run" || !report.data?.baselines ? (
        <p className="mt-6 rounded-3xl border border-dashed border-line p-6 text-muted">No eval report yet.</p>
      ) : (
        <div className="mt-6 space-y-6">
          <p className="text-sm text-muted">
            Provider {report.data.provider} · model {report.data.model} · live provider {report.data.live_provider}
          </p>
          <div className="h-64 w-full min-w-0 rounded-3xl border border-line bg-card p-4">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={rows}>
                <CartesianGrid strokeDasharray="3 3" stroke="#3c352c" />
                <XAxis dataKey="baseline" stroke="#b7aea3" />
                <YAxis domain={[0, 100]} stroke="#b7aea3" />
                <Tooltip />
                <Bar dataKey="accuracy" fill="#8fd0b4" name="Correct action %" radius={6} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          {report.data.baselines.C?.metrics.accuracy_by_language ? (
            <p className="text-sm text-muted">
              Full agent by language:{" "}
              {Object.entries(report.data.baselines.C.metrics.accuracy_by_language)
                .map(([language, score]) => `${language} ${score}`)
                .join(" · ")}
            </p>
          ) : null}
          <FailedCases rows={report.data.baselines.C?.rows ?? []} />
          <div className="grid gap-3 md:grid-cols-3">
            {Object.entries(report.data.baselines).map(([name, value]) => (
              <article key={name} className="rounded-3xl border border-line bg-card p-4">
                <h2 className="font-display text-2xl">Baseline {name}</h2>
                <p>{value.metrics.cases} cases</p>
                <p>Correct action {value.metrics.correct_action}</p>
                <p>Policy violations executed {value.metrics.policy_violations_executed}</p>
                <p>Unsupported claims {value.metrics.unsupported_claims}</p>
                <p>
                  Latency p50 {value.metrics.latency_ms_p50} ms / p95 {value.metrics.latency_ms_p95} ms
                </p>
                <p>Cost {value.metrics.cost_source === "unknown" ? "unknown" : value.metrics.estimated_cost_usd}</p>
              </article>
            ))}
          </div>
        </div>
      )}
      {who && who.role !== "customer" ? (
        <p className="mt-4 text-sm text-muted">Running evals resets the simulated store. Use the CLI for a full split.</p>
      ) : null}
    </section>
  );
}
