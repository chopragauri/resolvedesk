"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { use, useState } from "react";
import { api, EvidenceItem, readEvents, RunEvent, Ticket, useProfile } from "@/lib/api";

type Detail = Ticket & {
  messages: { id: string; author_role: string; body: string }[];
  runs: { id: string; status: string }[];
};

function rupee(cents?: number) {
  if (cents == null) return "";
  return `₹${(cents / 100).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
}

function EvidenceLine({ item }: { item: EvidenceItem }) {
  if (item.kind === "policy") {
    return (
      <>
        <span className="font-medium">{item.title}</span>
        {item.snippet ? <span className="mt-1 block text-muted">{item.snippet}</span> : null}
      </>
    );
  }
  if (item.kind === "shipment") {
    return (
      <span>
        Shipment {item.status} · {item.carrier} · {item.tracking_number}
      </span>
    );
  }
  if (item.kind === "payment") {
    return (
      <span>
        Paid {rupee(item.paid_cents)} · refunded {rupee(item.refunded_cents)} · left {rupee(item.remaining_cents)}
      </span>
    );
  }
  return (
    <span>
      {item.product ?? item.order_id} · {item.status}
      {item.total_cents != null ? ` · ${rupee(item.total_cents)}` : ""}
    </span>
  );
}

export default function TicketPage({ params }: { params: Promise<{ ticketId: string }> }) {
  const { ticketId } = use(params);
  const who = useProfile();
  const queryClient = useQueryClient();
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const ticket = useQuery({
    queryKey: ["ticket", ticketId],
    queryFn: () => api<Detail>(`/tickets/${ticketId}`),
  });
  const runId = ticket.data?.runs.at(-1)?.id;
  const events = useQuery({
    queryKey: ["events", runId],
    enabled: Boolean(runId),
    queryFn: () => readEvents(runId as string),
  });

  const decide = useMutation({
    mutationFn: (decision: "approve" | "reject" | "escalate") =>
      api(`/runs/${runId}/approval`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason,
          edited_amount_cents: amount ? Math.round(Number(amount) * 100) : null,
        }),
      }),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["ticket", ticketId] });
      await queryClient.invalidateQueries({ queryKey: ["events", runId] });
    },
    onError: (reasonError: Error) => setError(reasonError.message),
  });

  if (!who || who.role === "customer") {
    return <p>Sign in as staff from the desk.</p>;
  }
  if (ticket.isLoading) return <p>Loading the ticket…</p>;
  if (ticket.isError || !ticket.data) return <p className="text-danger">This ticket is unavailable.</p>;

  const waiting = ticket.data.runs.at(-1)?.status === "waiting_approval";
  const timeline = events.data ?? [];
  const proposal = [...timeline].reverse().find((event) => event.action);
  const evidence = [...timeline].reverse().find((event) => event.evidence?.length)?.evidence ?? [];
  const gate = [...timeline].reverse().find((event) => event.gate)?.gate;
  const rupees = proposal?.amount_cents != null ? rupee(proposal.amount_cents) : null;

  return (
    <section className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
      <div>
        <h1 className="font-display text-3xl">{ticket.data.subject}</h1>
        <p className="mt-1 text-sm text-muted" data-testid="ticket-status">
          {ticket.data.status.replaceAll("_", " ")}
        </p>
        <div className="mt-4 space-y-3">
          {ticket.data.messages.map((message) => (
            <article key={message.id} className="rounded-2xl border border-line bg-card p-3">
              <p className="text-xs uppercase text-muted">{message.author_role}</p>
              <p data-testid={message.author_role === "agent" ? "reply" : undefined}>{message.body}</p>
            </article>
          ))}
        </div>
      </div>
      <div className="space-y-4">
        <section className="rounded-3xl border border-line bg-card p-4" data-testid="evidence">
          <h2 className="font-display text-xl">Evidence</h2>
          {evidence.length === 0 ? <p className="mt-2 text-sm text-muted">No evidence recorded for this run.</p> : null}
          <ul className="mt-3 space-y-2 text-sm">
            {evidence.map((item) => (
              <li key={item.id ?? item.kind} className="rounded-xl bg-background px-3 py-2">
                <EvidenceLine item={item} />
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded-3xl border border-line bg-card p-4">
          <h2 className="font-display text-xl">Timeline</h2>
          {events.isLoading ? <p className="mt-2">Loading events…</p> : null}
          {events.data?.length === 0 ? <p className="mt-2 text-muted">No events yet.</p> : null}
          <ol className="mt-3 space-y-2 text-sm">
            {events.data?.map((event: RunEvent) => (
              <li key={event.seq} className="rounded-xl bg-background px-3 py-2">
                <span className="font-medium">{event.node ?? event.type}</span>
                {event.latency_ms != null ? <span className="text-muted"> · {event.latency_ms} ms</span> : null}
                {event.action ? <span className="block text-muted">{event.action}</span> : null}
              </li>
            ))}
          </ol>
        </section>
        {waiting ? (
          <form
            className="rounded-3xl border border-line bg-card p-4"
            data-testid="approval-card"
            onSubmit={(event) => {
              event.preventDefault();
              decide.mutate("approve");
            }}
          >
            <h2 className="font-display text-xl">Approval</h2>
            {proposal ? (
              <p className="mt-2 text-sm" data-testid="proposal">
                {proposal.action?.replaceAll("_", " ")}
                {proposal.order_id ? ` · ${proposal.order_id}` : ""}
                {rupees ? ` · ${rupees}` : ""}
              </p>
            ) : null}
            {proposal?.policy_citations?.length ? (
              <p className="mt-1 text-sm text-muted">Cited {proposal.policy_citations.join(", ")}</p>
            ) : null}
            {gate?.reasons?.length ? (
              <p className="mt-1 text-sm text-muted">Gate {gate.reasons.join(", ")}</p>
            ) : null}
            <label className="mt-3 block text-sm" htmlFor="amount">
              Edit amount in rupees
            </label>
            <input
              id="amount"
              inputMode="decimal"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              className="mt-1 w-full rounded-xl border border-line bg-background px-3 py-2"
            />
            <label className="mt-3 block text-sm" htmlFor="reason">
              Reason
            </label>
            <input
              id="reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              className="mt-1 w-full rounded-xl border border-line bg-background px-3 py-2"
            />
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="submit" data-testid="approve" className="rounded-full bg-accent px-4 py-2 text-accent-foreground">
                Approve
              </button>
              <button type="button" className="rounded-full border border-line px-4 py-2" onClick={() => decide.mutate("reject")}>
                Reject
              </button>
              <button type="button" className="rounded-full border border-line px-4 py-2" onClick={() => decide.mutate("escalate")}>
                Escalate
              </button>
            </div>
            {error ? <p className="mt-2 text-danger">{error}</p> : null}
          </form>
        ) : null}
      </div>
    </section>
  );
}
