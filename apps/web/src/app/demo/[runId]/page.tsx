"use client";

import { useQuery } from "@tanstack/react-query";
import { use, useEffect, useState } from "react";
import { api } from "@/lib/api";

type Demo = {
  id: string;
  title: string;
  language: string;
  messages: { role: string; body: string }[];
  events: { type: string; node?: string; latency_ms?: number; reply?: string }[];
};

export default function DemoRunPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = use(params);
  const demo = useQuery({
    queryKey: ["demo", runId],
    queryFn: () => api<Demo>(`/demo/runs/${runId}`),
  });
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing || !demo.data) return;
    if (cursor >= demo.data.events.length) return;
    const timer = window.setTimeout(() => setCursor((value) => value + 1), 700);
    return () => window.clearTimeout(timer);
  }, [playing, cursor, demo.data]);

  if (demo.isLoading) return <p>Loading the recording…</p>;
  if (demo.isError || !demo.data) return <p className="text-danger">This recording is unavailable.</p>;

  return (
    <section>
      <h1 className="font-display text-3xl">{demo.data.title}</h1>
      <p className="mt-2 text-muted">Replay only. No model is called.</p>
      <button
        type="button"
        className="mt-4 rounded-full bg-accent px-4 py-2 text-accent-foreground"
        onClick={() => {
          setCursor(0);
          setPlaying(true);
        }}
      >
        Play
      </button>
      <div className="mt-4 space-y-2">
        {demo.data.messages.map((message, index) => (
          <p key={index} className="rounded-2xl border border-line bg-card px-3 py-2">
            <span className="text-xs uppercase text-muted">{message.role}</span>
            <span className="block">{message.body}</span>
          </p>
        ))}
      </div>
      <ol className="mt-4 space-y-2">
        {demo.data.events.slice(0, cursor).map((event, index) => (
          <li key={index} className="rounded-2xl bg-card px-3 py-2 text-sm">
            {event.node ?? event.type}
            {event.latency_ms != null ? ` · ${event.latency_ms} ms` : ""}
            {event.reply ? <span className="block">{event.reply}</span> : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
