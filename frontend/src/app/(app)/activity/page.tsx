"use client";
import { ActivityTable } from "@/components/activity-table";
import { Page, Panel, Ready } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { Audit } from "@/lib/types";

export default function Activity() {
  const log = useApi<Audit[]>("/audit");
  return <Page title="Activity log" lead="The last 200 actions across the firm. The database refuses changes to past entries."><Panel flush><Ready of={log}>{(rows) => <ActivityTable rows={rows} />}</Ready></Panel></Page>;
}
