"use client";
import { useRouter } from "next/navigation";
import { CompanyForm } from "@/components/company-form";
import { Page } from "@/components/ui";
import { api } from "@/lib/api";
import type { Company } from "@/lib/types";

export default function NewClient() {
  const router = useRouter();
  return (
    <Page title="Add client" lead="Only the name, entity type and home state are needed to begin. The rest makes the result more exact.">
      <CompanyForm onSave={async (body) => { const c = await api<Company>("/companies", { body }); router.push(`/clients/${c.id}/sales`); }} />
    </Page>
  );
}
