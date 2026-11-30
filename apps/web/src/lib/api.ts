"use client";

import { useSyncExternalStore } from "react";
import type { components } from "@/lib/schema";

export type MessageResponse = components["schemas"]["MessageOut"];

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Profile = {
  id: string;
  email: string;
  full_name: string;
  role: "customer" | "agent" | "supervisor";
  locale: string;
};

export type Ticket = {
  id: string;
  customer_id: string;
  status: string;
  subject: string;
  language: string;
  updated_at: string;
};

export type RunEvent = {
  seq: number;
  type: string;
  node?: string;
  latency_ms?: number;
  action?: string;
  reply?: string;
  status?: string;
  amount_cents?: number;
  order_id?: string;
  reason_code?: string;
  question?: string;
  policy_citations?: string[];
  gate?: { ok?: boolean; reasons?: string[] };
  evidence?: EvidenceItem[];
};

export type EvidenceItem = {
  id?: string;
  kind?: string;
  order_id?: string;
  status?: string;
  product?: string;
  total_cents?: number;
  carrier?: string;
  tracking_number?: string;
  paid_cents?: number;
  refunded_cents?: number;
  remaining_cents?: number;
  title?: string;
  snippet?: string;
};

export function token(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem("resolvedesk.token");
}

function profileRaw(): string | null {
  return sessionStorage.getItem("resolvedesk.profile");
}

function emitAuth() {
  window.dispatchEvent(new Event("resolvedesk-auth"));
}

export function useProfile(): Profile | null {
  const raw = useSyncExternalStore(
    (callback) => {
      window.addEventListener("resolvedesk-auth", callback);
      return () => window.removeEventListener("resolvedesk-auth", callback);
    },
    profileRaw,
    () => null,
  );
  return raw ? (JSON.parse(raw) as Profile) : null;
}

export function signOut() {
  sessionStorage.removeItem("resolvedesk.token");
  sessionStorage.removeItem("resolvedesk.profile");
  emitAuth();
}

export async function login(email: string): Promise<Profile> {
  const response = await fetch(`${API_URL}/auth/dev/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!response.ok) throw new Error("Sign-in failed");
  const body = (await response.json()) as { token: string; customer: Profile };
  sessionStorage.setItem("resolvedesk.token", body.token);
  sessionStorage.setItem("resolvedesk.profile", JSON.stringify(body.customer));
  emitAuth();
  return body.customer;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  const current = token();
  if (current) headers.set("Authorization", `Bearer ${current}`);
  const response = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || response.statusText);
  }
  return (await response.json()) as T;
}

export async function readEvents(runId: string, after = 0): Promise<RunEvent[]> {
  const headers = new Headers();
  const current = token();
  if (current) headers.set("Authorization", `Bearer ${current}`);
  headers.set("Last-Event-ID", String(after));
  const response = await fetch(`${API_URL}/runs/${runId}/events`, { headers });
  if (!response.ok) throw new Error("Could not load the timeline");
  const text = await response.text();
  return text
    .split("\n\n")
    .map((block) => block.split("\n").find((line) => line.startsWith("data: "))?.slice(6))
    .filter((line): line is string => Boolean(line))
    .map((line) => JSON.parse(line) as RunEvent);
}

export const customers = [
  { email: "aarav.shah@example.test", name: "Aarav Shah", note: "English" },
  { email: "priya.nair@example.test", name: "Priya Nair", note: "Hindi" },
  { email: "rohan.mehta@example.test", name: "Rohan Mehta", note: "Hinglish" },
];

export const staff = [
  { email: "agent@example.test", name: "Agent Iyer", note: "Approves up to ₹5,000" },
  { email: "supervisor@example.test", name: "Supervisor Khan", note: "Any amount" },
];
