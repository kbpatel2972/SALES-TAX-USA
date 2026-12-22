"use client";
import { useState } from "react";
import { useUser } from "@/components/shell";
import { Button, Field, Notice, Page, Panel, formValues, useSubmit } from "@/components/ui";
import { api } from "@/lib/api";

export default function Account() {
  const user = useUser();
  const [saved, setSaved] = useState(false);
  const { busy, error, onSubmit } = useSubmit(async (form) => { setSaved(false); await api("/me/password", { body: formValues(form) }); form.reset(); setSaved(true); });
  return (
    <Page title="Your account" lead={`${user.name}, ${user.email}`}>
      <div className="max-w-md"><Panel title="Change password" note="This signs you out everywhere else."><form method="post" onSubmit={onSubmit} className="space-y-4">
        <Field label="Current password" required><input name="current" type="password" autoComplete="current-password" /></Field>
        <Field label="New password" required hint="At least 12 characters."><input name="new" type="password" minLength={12} autoComplete="new-password" /></Field>
        {error && <Notice tone="bad">{error}</Notice>}{saved && <Notice tone="good">Password changed.</Notice>}
        <Button type="submit" kind="primary" busy={busy}>Change password</Button></form></Panel></div>
    </Page>
  );
}
