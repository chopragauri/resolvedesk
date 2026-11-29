"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";

export default function DemoIndex() {
  const runs = useQuery({
    queryKey: ["demos"],
    queryFn: () => api<{ items: { id: string; title: string; language: string }[] }>("/demo/runs"),
  });
  return (
    <section>
      <h1 className="font-display text-3xl">Recorded demos</h1>
      <p className="mt-2 text-muted">These replays were saved from real runs. Opening one does not call a model.</p>
      {runs.isLoading ? <p className="mt-6">Loading recordings…</p> : null}
      {runs.isError ? <p className="mt-6 text-danger">Recordings could not be loaded.</p> : null}
      {runs.data?.items.length === 0 ? <p className="mt-6 text-muted">No recordings have been saved.</p> : null}
      <ul className="mt-4 grid gap-3">
        {runs.data?.items.map((run) => (
          <li key={run.id}>
            <Link href={`/demo/${run.id}`} className="block rounded-3xl border border-line bg-card px-4 py-3">
              <span className="font-medium">{run.title}</span>
              <span className="mt-1 block text-sm text-muted">{run.language}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
