/** node build.mjs data.json OUTPUT.html : one file with the app's screens, styles, font and recorded answers. */
import { build } from "esbuild";
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const front = here("../frontend");
const need = createRequire(`${front}/package.json`);
const [data, output] = process.argv.slice(2);

const css = `${readFileSync(`${front}/src/app/globals.css`, "utf8")}\n@source "${here("./app.tsx")}";
#page .grid > :last-child { scroll-margin-top: 4rem; }
@media (width >= 64rem) { #root aside { top: 2rem; height: calc(100dvh - 2rem); } }`;
const styles = await need("postcss")([need("@tailwindcss/postcss")({ base: front, optimize: true })]).process(css, { from: `${front}/src/app/globals.css` });
const font = readFileSync(`${front}/node_modules/@fontsource-variable/public-sans/files/public-sans-latin-wght-normal.woff2`).toString("base64");

const js = await build({
  entryPoints: [here("./app.tsx")], bundle: true, minify: true, write: false, format: "iife", target: "es2022", jsx: "automatic", charset: "utf8",
  define: { "process.env.NODE_ENV": '"production"' }, tsconfigRaw: { compilerOptions: { jsx: "react-jsx" } }, nodePaths: [`${front}/node_modules`],
  alias: { "next/link": here("./next/link.tsx"), "next/navigation": here("./next/navigation.ts"), "@": `${front}/src` },
});
const packed = gzipSync(JSON.stringify(JSON.parse(readFileSync(data, "utf8"))), { level: 9 }).toString("base64");

writeFileSync(output, `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Sales tax app, review copy with sample data</title>
<style>@font-face{font-family:"Public Sans Variable";font-weight:100 900;font-display:swap;src:url(data:font/woff2;base64,${font}) format("woff2")}
${styles.css.replace(/<\/style/gi, "<\\/style")}</style>
</head>
<body>
<div id="root"><p style="padding:24px">Opening the review copy. If this message stays, open the file in Chrome, Edge or Safari.</p></div>
<script type="application/octet-stream" id="data">${packed}</script>
<script>${js.outputFiles[0].text.replace(/<\/script/gi, "<\\/script")}</script>
</body>
</html>
`);
