import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { dirname, posix, resolve } from "node:path";
import { parseEnv } from "node:util";
import { buildSync } from "esbuild";
const env = process.argv[2] || process.env.APP_ENV || "local";
if (!["local", "dev"].includes(env)) throw Error("Unknown APP_ENV");
const envFile = resolve("..", ".env." + env);
const settings = parseEnv(readFileSync(existsSync(envFile) ? envFile : envFile + ".example", "utf8"));
const local = env === "local";
const origin = (local && process.env.API_ORIGIN) || settings.MINIPROGRAM_API_ORIGIN;
if (!origin) throw Error("Set MINIPROGRAM_API_ORIGIN in " + envFile);
const url = new URL(origin);
if (!(url.protocol === "https:" || (local && url.protocol === "http:"))) {
  throw Error("Invalid MINIPROGRAM_API_ORIGIN protocol in " + envFile);
}
const cloudEnv = local ? "" : settings.MINIPROGRAM_CLOUD_ENV;
const service = local ? "" : settings.MINIPROGRAM_SERVICE;
if (!local && (!cloudEnv || !service)) {
  throw Error("Set MINIPROGRAM_CLOUD_ENV and MINIPROGRAM_SERVICE in " + envFile);
}
const projectDir = `dist/${env}`;
const appDir = `${projectDir}/app`;
rmSync(appDir, { recursive: true, force: true });
execFileSync("node", ["node_modules/typescript/bin/tsc", "--outDir", appDir], { stdio: "inherit" });
cpSync("src", appDir, {
  recursive: true,
  filter: (path) => !path.endsWith(".ts"),
});
const vendor = "node_modules/tdesign-miniprogram/miniprogram_dist";
const target = `${appDir}/vendor/tdesign`;
const appConfig = JSON.parse(readFileSync(appDir + "/app.json", "utf8"));
const components = new Set();
const assets = new Set();

function copyAsset(path) {
  if (assets.has(path)) return;
  assets.add(path);
  const source = readFileSync(vendor + "/" + path, "utf8");
  mkdirSync(dirname(target + "/" + path), { recursive: true });
  cpSync(vendor + "/" + path, target + "/" + path);
  // Follow static template, stylesheet and WXS imports, including shared templates.
  for (const match of source.matchAll(/(?:src=|@import\s+|require\()\s*["']([^"']+\.(?:wxml|wxss|wxs))["']/g)) {
    copyAsset(posix.join(posix.dirname(path), match[1]));
  }
}

function includeComponent(path) {
  if (components.has(path)) return;
  components.add(path);
  for (const ext of ["json", "wxml", "wxss"]) copyAsset(path + "." + ext);
  const config = JSON.parse(readFileSync(vendor + "/" + path + ".json", "utf8"));
  for (const child of Object.values(config.usingComponents || {})) {
    const dependency = child.startsWith("tdesign-miniprogram/")
      ? child.slice("tdesign-miniprogram/".length)
      : posix.join(posix.dirname(path), child);
    includeComponent(dependency);
  }
  config.usingComponents = Object.fromEntries(
    Object.entries(config.usingComponents || {}).map(([name, child]) => [
      name,
      child.startsWith("tdesign-miniprogram/")
        ? "/vendor/tdesign/" + child.slice("tdesign-miniprogram/".length)
        : child,
    ]),
  );
  writeFileSync(target + "/" + path + ".json", JSON.stringify(config) + "\n");
}

const localComponents = new Set();
function includeRegistered(config) {
  for (const path of Object.values(config.usingComponents || {})) {
    if (path.startsWith("/vendor/tdesign/")) includeComponent(path.slice("/vendor/tdesign/".length));
    else if (!localComponents.has(path)) {
      localComponents.add(path);
      includeRegistered(JSON.parse(readFileSync(appDir + path + ".json", "utf8")));
    }
  }
}

for (const config of [JSON.parse(readFileSync(appDir + "/custom-tab-bar/index.json", "utf8")), appConfig, ...appConfig.pages.map(page =>
  JSON.parse(readFileSync(appDir + "/" + page + ".json", "utf8")))]) {
  includeRegistered(config);
}
buildSync({
  entryPoints: [...components].map(path => vendor + "/" + path + ".js"),
  outbase: vendor,
  outdir: target,
  bundle: true,
  minify: true,
  format: "cjs",
  target: "es2019",
  nodePaths: [resolve(vendor + "/miniprogram_npm")],
});
buildSync({
  entryPoints: ["src/api/environment.ts"],
  outfile: `${appDir}/api/environment.js`,
  format: "cjs",
  target: "es2019",
  define: {
    MINIPROGRAM_ENV: JSON.stringify({ local, origin: url.origin, cloudEnv, service }),
  },
});
const config = JSON.parse(readFileSync("project.config.json", "utf8"));
config.miniprogramRoot = "app/";
config.projectname += "-" + env;
writeFileSync(projectDir + "/project.config.json", JSON.stringify(config, null, 2) + "\n");
