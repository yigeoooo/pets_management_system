import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { buildSync } from "esbuild";
const env = process.argv[2] || process.env.APP_ENV || "local";
if (!["local", "dev"].includes(env)) throw Error("Unknown APP_ENV");
const origin =
  process.env.API_ORIGIN || (env === "local" ? "http://127.0.0.1:5080" : "https://8.156.42.130");
if (!origin || (env === "dev" && !origin.startsWith("https://")))
  throw Error("dev requires an HTTPS API_ORIGIN");
const projectDir = `dist/${env}`;
const appDir = `${projectDir}/app`;
rmSync(projectDir, { recursive: true, force: true });
execFileSync("node", ["node_modules/typescript/bin/tsc", "--outDir", appDir], { stdio: "inherit" });
cpSync("src", appDir, {
  recursive: true,
  filter: (path) => !path.endsWith(".ts"),
});
const vendor = "node_modules/tdesign-miniprogram/miniprogram_dist";
const target = `${appDir}/vendor/tdesign`;
mkdirSync(target + "/icon", { recursive: true });
for (const ext of ["json", "wxml", "wxss"]) {
  cpSync(vendor + "/icon/icon." + ext, target + "/icon/icon." + ext);
}
cpSync(vendor + "/common/style", target + "/common/style", { recursive: true });
cpSync(vendor + "/common/utils.wxs", target + "/common/utils.wxs");
buildSync({
  entryPoints: [vendor + "/icon/icon.js"],
  outfile: target + "/icon/icon.js",
  bundle: true,
  format: "cjs",
  target: "es2019",
  alias: { tslib: resolve(vendor + "/miniprogram_npm/tslib/index.js") },
});
writeFileSync(
  `${appDir}/api/environment.js`,
  "exports.env = " +
    JSON.stringify({ local: env === "local", origin: new URL(origin).origin }) +
    ";\n",
);
const config = JSON.parse(readFileSync("project.config.json", "utf8"));
config.miniprogramRoot = "app/";
config.projectname += "-" + env;
writeFileSync(projectDir + "/project.config.json", JSON.stringify(config, null, 2) + "\n");
