"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api, customers, login, Ticket, useProfile } from "@/lib/api";

type MessageResponse = {
  ticket_id: string;
  run_id: string;
  status: string;
  reply: string | null;
};

type TicketDetail = Ticket & {
  messages: { id: string; author_role: string; body: string }[];
  runs: { id: string; status: string }[];
};

function statusLabel(status: string) {
  if (status === "waiting_approval") return "waiting for approval";
  if (status === "waiting_customer") return "waiting for you";
  return status.replaceAll("_", " ");
}

export default function ChatPage() {
  const queryClient = useQueryClient();
  const who = useProfile();
  const [text, setText] = useState("Please refund order ord_aarav_hoodie. It arrived damaged.");
  const [ticketId, setTicketId] = useState<string | null>(null);
  const [draft, setDraft] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const tickets = useQuery({
    queryKey: ["my-tickets", who?.id],
    enabled: Boolean(who),
    queryFn: () => api<{ items: Ticket[] }>("/tickets"),
  });
  const activeId = draft ? null : (ticketId ?? tickets.data?.items[0]?.id ?? null);
  const ticket = useQuery({
    queryKey: ["ticket", activeId, who?.id],
    enabled: Boolean(activeId && who),
    queryFn: () => api<TicketDetail>(`/tickets/${activeId}`),
  });

  const waitingRun = ticket.data?.runs.at(-1);
  const waitingForCustomer = waitingRun?.status === "waiting_customer";
  const waitingForStaff = waitingRun?.status === "waiting_approval";
  const send = useMutation({
    mutationFn: (body: string) => {
      if (waitingForCustomer && waitingRun) {
        return api<MessageResponse>(`/runs/${waitingRun.id}/reply`, {
          method: "POST",
          body: JSON.stringify({ body }),
        });
      }
      return api<MessageResponse>("/messages", {
        method: "POST",
        body: JSON.stringify({ body, ticket_id: activeId }),
      });
    },
    onSuccess: (result) => {
      setDraft(false);
      setTicketId(result.ticket_id);
      setText("");
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["ticket", result.ticket_id] });
      void queryClient.invalidateQueries({ queryKey: ["my-tickets"] });
    },
    onError: (reason: Error) => setError(reason.message),
  });

  async function choose(email: string) {
    await login(email);
    setTicketId(null);
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    send.mutate(text.trim());
  }

  if (!who || who.role !== "customer") {
    return (
      <section className="mx-auto max-w-xl">
        <h1 className="font-display text-3xl">Customer chat</h1>
        <p className="mt-2 text-muted">Sign in as a simulated customer. Nothing here is a real person or a real charge.</p>
        <div className="mt-6 grid gap-3">
          {customers.map((person) => (
            <button
              key={person.email}
              type="button"
              data-testid={`persona-${person.email}`}
              className="rounded-2xl border border-line bg-card px-4 py-3 text-left"
              onClick={() => void choose(person.email)}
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
    <section className="grid gap-6 lg:grid-cols-[1fr_280px]">
      <div>
        <h1 className="font-display text-3xl">Hello, {who.full_name}</h1>
        <p className="mt-1 text-sm text-muted" data-testid="ticket-status">
          {ticket.data ? `Ticket ${statusLabel(ticket.data.status)}` : "No ticket yet"}
        </p>
        <div className="mt-4 min-h-64 space-y-3 rounded-3xl border border-line bg-card p-4" data-testid="thread">
          {ticket.isLoading ? <p>Loading the thread…</p> : null}
          {ticket.isError ? <p className="text-danger">The thread could not be loaded.</p> : null}
          {ticket.data?.messages.length === 0 ? <p className="text-muted">No messages yet.</p> : null}
          {ticket.data?.messages.map((message) => (
            <article key={message.id} className="rounded-2xl bg-background px-3 py-2">
              <p className="text-xs uppercase tracking-wide text-muted">{message.author_role}</p>
              <p data-testid={message.author_role === "agent" ? "reply" : undefined}>{message.body}</p>
            </article>
          ))}
        </div>
        <form onSubmit={onSubmit} className="mt-4 flex flex-col gap-2 sm:flex-row">
          <label className="sr-only" htmlFor="message">
            Message
          </label>
          <textarea
            id="message"
            data-testid="composer"
            value={text}
            onChange={(event) => setText(event.target.value)}
            className="min-h-24 flex-1 rounded-2xl border border-line bg-card p-3"
          />
          <button
            type="submit"
            data-testid="send"
            disabled={send.isPending || waitingForStaff || !text.trim()}
            className="rounded-full bg-accent px-5 py-2 text-accent-foreground disabled:opacity-50"
          >
            {send.isPending ? "Sending…" : waitingForCustomer ? "Reply" : "Send"}
          </button>
        </form>
        {waitingForStaff ? (
          <p className="mt-2 text-sm text-muted">A person on the desk is reviewing this. You can send another message after they answer.</p>
        ) : null}
        {error ? <p className="mt-2 text-danger">{error}</p> : null}
      </div>
      <aside className="rounded-3xl border border-line bg-card p-4 text-sm">
        <button
          type="button"
          className="rounded-full border border-line px-3 py-1"
          onClick={() => {
            setDraft(true);
            setTicketId(null);
            setText("");
          }}
        >
          New message
        </button>
        <ul className="mt-3 space-y-2">
          {tickets.data?.items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={`w-full rounded-2xl px-3 py-2 text-left ${item.id === activeId ? "bg-background" : ""}`}
                onClick={() => {
                  setDraft(false);
                  setTicketId(item.id);
                }}
              >
                <span className="block">{item.subject}</span>
                <span className="text-muted">{statusLabel(item.status)}</span>
              </button>
            </li>
          ))}
        </ul>
        {tickets.data?.items.length === 0 ? <p className="mt-3 text-muted">No earlier tickets.</p> : null}
      </aside>
    </section>
  );
}
