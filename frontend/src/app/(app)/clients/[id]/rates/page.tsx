"use client";
import { useParams } from "next/navigation";
import { RateCalculator } from "@/components/rate-calculator";
import { Ready } from "@/components/ui";
import { useApi } from "@/lib/api";
import type { Company } from "@/lib/types";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  const company = useApi<Company>(`/companies/${id}`);
  return <Ready of={company}>{(c) => <RateCalculator locations={c.locations} />}</Ready>;
}
