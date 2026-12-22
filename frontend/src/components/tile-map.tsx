import Link from "next/link";
import type { StateResult } from "@/lib/types";
import { title } from "@/lib/format";
import { statusLook } from "./status";
import { cx } from "./ui";

// Column and row of each state in the usual tile layout of the United States.
const AT: Record<string, [number, number]> = {
  AK: [1, 1], ME: [12, 1], VT: [11, 2], NH: [12, 2], WA: [2, 3], ID: [3, 3], MT: [4, 3], ND: [5, 3], MN: [6, 3], IL: [7, 3], WI: [8, 3], MI: [9, 3], NY: [10, 3], RI: [11, 3], MA: [12, 3],
  OR: [2, 4], NV: [3, 4], WY: [4, 4], SD: [5, 4], IA: [6, 4], IN: [7, 4], OH: [8, 4], PA: [9, 4], NJ: [10, 4], CT: [11, 4],
  CA: [2, 5], UT: [3, 5], CO: [4, 5], NE: [5, 5], MO: [6, 5], KY: [7, 5], WV: [8, 5], VA: [9, 5], MD: [10, 5], DE: [11, 5],
  AZ: [3, 6], NM: [4, 6], KS: [5, 6], AR: [6, 6], TN: [7, 6], NC: [8, 6], SC: [9, 6], DC: [10, 6],
  OK: [5, 7], LA: [6, 7], MS: [7, 7], AL: [8, 7], GA: [9, 7], HI: [1, 8], TX: [5, 8], FL: [10, 8],
};
export const KEY = ["REGISTRATION REQUIRED", "PROFESSIONAL REVIEW REQUIRED", "APPROACHING NEXUS", "COLLECTION REQUIRED", "REGISTRATION COMPLETED", "NO NEXUS IDENTIFIED"];

export function TileMap({ states, base, dim }: { states: StateResult[]; base: string; dim: (s: StateResult) => boolean }) {
  return (
    <div>
      <div className="grid gap-[3px]" style={{ gridTemplateColumns: "repeat(12, minmax(0, 1fr))" }}>
        {states.map((s) => {
          const { icon: Icon, tag } = statusLook(s.status);
          const [col, row] = AT[s.state];
          return (
            <Link key={s.state} href={`${base}/states/${s.state}`} style={{ gridColumn: col, gridRow: row }} title={`${s.name}: ${title(s.status)}`} aria-label={`${s.name}: ${title(s.status)}`}
              className={cx("flex aspect-square flex-col items-center justify-center rounded font-bold transition hover:ring-2 hover:ring-brand", tag, dim(s) && "opacity-25")}>
              <span className="text-[11px] leading-none sm:text-sm">{s.state}</span>
              {s.status !== "NO NEXUS IDENTIFIED" && <Icon className="mt-1 hidden size-3.5 sm:block" aria-hidden />}
            </Link>
          );
        })}
      </div>
      <ul className="mt-4 flex flex-wrap gap-x-4 gap-y-1.5 text-sm text-soft">
        {KEY.map((k) => {
          const { icon: Icon, tag } = statusLook(k);
          return <li key={k} className="flex items-center gap-1.5"><span className={cx("grid size-5 place-items-center rounded", tag)}><Icon className="size-3.5" aria-hidden /></span>{title(k)}</li>;
        })}
      </ul>
    </div>
  );
}
