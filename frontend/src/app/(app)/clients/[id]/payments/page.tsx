import { Suspense } from "react";
import { Periods } from "@/components/periods";

export default function Page() { return <Suspense><Periods mode="payments" /></Suspense>; }
