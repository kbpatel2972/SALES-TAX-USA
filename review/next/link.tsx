import type { AnchorHTMLAttributes } from "react";
import { go } from "./navigation";

export default function Link({ href, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  return <a href={`#${href}`} onClick={(e) => { onClick?.(e); if (!e.defaultPrevented && !e.metaKey && !e.ctrlKey) { e.preventDefault(); go(href); } }} {...rest} />;
}
