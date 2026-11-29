"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { api, login, staff, Ticket, useProfile } from "@/lib/api";

export default function DeskPage() {
  const who = useProfile();
  const [revision, setRevision] = useState(0);
  const tickets = useQuery({
    queryKey: ["tickets", who?.id, revision],
    enabled: Boolean(who && who.role !== "customer"),
    queryFn: () => api<{ items: Ticket[] }>("/tickets"),
  });

  if (!who || who.role === "customer") {
    return (
      <section className="mx-auto max-w-xl">
        <h1 className="font-display text-3xl">Staff desk</h1>
        <p className="mt-2 text-muted">Sign in to review the queue. Agents can approve refunds up to ₹5,000.</p>
        <div className="mt-6 grid gap-3">
          {staff.map((person) => (
            <button
              key={person.email}
              type="button"
              data-testid={`persona-${person.email}`}
              className="rounded-2xl border border-line bg-card px-4 py-3 text-left"
              onClick={async () => {
                await login(person.email);
                setRevision((value) => value + 1);
              }}
            >
              <span className="block font-medium">{person.name}</span>
              <span className="text-sm text-muted">{person.note}</span>
            </button>
          ))}
        </div>
      </section>
    );
  }

  return (
    <section>
      <h1 className="font-display text-3xl">Queue</h1>
      {tickets.isLoading ? <p className="mt-4">Loading tickets…</p> : null}
      {tickets.isError ? <p className="mt-4 text-danger">The queue could not be loaded.</p> : null}
      {tickets.data?.items.length === 0 ? <p className="mt-4 text-muted">The queue is empty.</p> : null}
      <ul className="mt-4 divide-y divide-line overflow-hidden rounded-3xl border border-line bg-card">
        {tickets.data?.items.map((ticket) => (
          <li key={ticket.id}>
            <Link href={`/desk/${ticket.id}`} data-testid="ticket-link" className="block px-4 py-3 hover:bg-background">
              <span className="font-medium">{ticket.subject}</span>
              <span className="mt-1 block text-sm text-muted">
                {ticket.status.replaceAll("_", " ")} · {ticket.language}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
