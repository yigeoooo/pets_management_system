import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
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
const components = ["icon", "tag"];
for (const component of components) {
  mkdirSync(target + "/" + component, { recursive: true });
  for (const ext of ["json", "wxml", "wxss"]) {
    const asset = "/" + component + "/" + component + "." + ext;
    cpSync(vendor + asset, target + asset);
  }
}
mkdirSync(target + "/common/template", { recursive: true });
cpSync(vendor + "/common/template/icon.wxml", target + "/common/template/icon.wxml");
cpSync(vendor + "/common/style", target + "/common/style", { recursive: true });
cpSync(vendor + "/common/utils.wxs", target + "/common/utils.wxs");
buildSync({
  entryPoints: components.map(name => vendor + "/" + name + "/" + name + ".js"),
  outbase: vendor,
  outdir: target,
  bundle: true,
  format: "cjs",
  target: "es2019",
  alias: { tslib: resolve(vendor + "/miniprogram_npm/tslib/index.js") },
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
