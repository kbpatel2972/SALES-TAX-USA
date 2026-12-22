"use client";
import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { Button, Field, Notice, formValues, useSubmit } from "./ui";

function Frame({ title, lead, children }: { title: string; lead: string; children: React.ReactNode }) {
  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="bg-rail px-6 py-8 text-white lg:flex lg:flex-col lg:justify-end lg:p-12">
        <p className="text-3xl leading-tight font-bold tracking-tight text-balance lg:text-5xl">Sales tax nexus, registration and compliance</p>
        <p className="mt-3 max-w-[46ch] text-white/75">Work out where each client has nexus, what to register, when to collect, and what is due next.</p>
      </div>
      <div className="flex items-center px-6 py-10 lg:px-16">
        <div className="w-full max-w-sm"><h1 className="text-2xl font-bold">{title}</h1><p className="mt-1 mb-6 text-soft">{lead}</p>{children}</div>
      </div>
    </main>
  );
}

export function Login() {
  const setup = useApi<{ needed: boolean }>("/setup");
  useEffect(() => { if (setup.data?.needed) window.location.replace("/setup"); }, [setup.data]);
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    await api("/login", { body: formValues(form) });
    const next = new URLSearchParams(window.location.search).get("next") ?? "/";
    window.location.assign(/^\/(?![/\\])/.test(next) ? next : "/"); // only paths on this site
  });
  return (
    <Frame title="Sign in" lead="Use the account your administrator gave you.">
      <form method="post" onSubmit={onSubmit} className="space-y-4">
        <Field label="Email" required><input name="email" type="email" autoComplete="username" /></Field>
        <Field label="Password" required><input name="password" type="password" autoComplete="current-password" /></Field>
        {error && <Notice tone="bad">{error}</Notice>}
        <Button type="submit" kind="primary" busy={busy} className="w-full">Sign in</Button>
      </form>
    </Frame>
  );
}

export function Setup() {
  const setup = useApi<{ needed: boolean; token_required: boolean }>("/setup");
  const [mismatch, setMismatch] = useState(false);
  useEffect(() => { if (setup.data && !setup.data.needed) window.location.replace("/login"); }, [setup.data]);
  const { busy, error, onSubmit } = useSubmit(async (form) => {
    const { again, ...body } = formValues(form);
    setMismatch(again !== body.password);
    if (again !== body.password) return;
    await api("/setup", { body: { ...body, setup_token: body.setup_token ?? "" } });
    window.location.assign("/");
  });
  return (
    <Frame title="Create the administrator" lead="This is the first account. It can add clients, staff and rules.">
      <form method="post" onSubmit={onSubmit} className="space-y-4">
        <Field label="Name" required><input name="name" autoComplete="name" maxLength={200} /></Field>
        <Field label="Email" required><input name="email" type="email" autoComplete="username" /></Field>
        <Field label="Password" required hint="At least 12 characters."><input name="password" type="password" minLength={12} autoComplete="new-password" /></Field>
        <Field label="Password again" required><input name="again" type="password" minLength={12} autoComplete="new-password" /></Field>
        {setup.data?.token_required && <Field label="Setup code" required hint="The SETUP_TOKEN value from the server settings."><input name="setup_token" type="password" autoComplete="off" /></Field>}
        {(mismatch || error) && <Notice tone="bad">{mismatch ? "The two passwords are different." : error}</Notice>}
        <Button type="submit" kind="primary" busy={busy} className="w-full">Create account</Button>
      </form>
    </Frame>
  );
}
