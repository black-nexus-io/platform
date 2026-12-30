import { cp, mkdir, rm } from "node:fs/promises";
import path from "node:path";

const appRoot = path.resolve("apps/web");
const standaloneRoot = path.join(appRoot, ".next/standalone/apps/web");
const staticSource = path.join(appRoot, ".next/static");
const staticTarget = path.join(standaloneRoot, ".next/static");

await mkdir(path.dirname(staticTarget), { recursive: true });
await rm(staticTarget, { recursive: true, force: true });
await cp(staticSource, staticTarget, { recursive: true });

const publicSource = path.join(appRoot, "public");
const publicTarget = path.join(standaloneRoot, "public");
await rm(publicTarget, { recursive: true, force: true });
await cp(publicSource, publicTarget, { recursive: true });

console.log(
    "Prepared standalone web output: static assets and public files copied.",
);
