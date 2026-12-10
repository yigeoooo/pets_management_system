const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");

function page(name) {
  const path = require.resolve("../dist/local/app/pages/" + name + "/index.js");
  let definition;
  global.Page = (options) => {
    definition = options;
  };
  delete require.cache[path];
  require(path);
  assert.ok(definition, name);
  return {
    ...definition,
    data: structuredClone(definition.data),
    setData(fields) {
      Object.assign(this.data, fields);
    },
  };
}

const tap = (dataset = {}) => ({ currentTarget: { dataset } });
const input = (key, value) => ({ ...tap({ key }), detail: { value } });

function device(origin) {
  const storage = new Map();
  const actions = [];
  const toasts = [];
  const wx = {
    getStorageSync: (key) => storage.get(key),
    setStorageSync: (key, value) => storage.set(key, value),
    removeStorageSync: (key) => storage.delete(key),
    showModal: async () => ({ confirm: true, content: "重复发布" }),
    showToast: ({ title }) => toasts.push(title),
    chooseMedia: async () => ({
      tempFiles: [{ tempFilePath: process.env.TEST_PHOTO }],
    }),
    navigateBack: () => actions.push("back"),
  };
  for (const name of ["reLaunch", "switchTab", "navigateTo", "redirectTo"]) {
    wx[name] = ({ url }) => actions.push(url);
  }
  // Only wx transport is substituted. The built page and API client make the request.
  async function request(options, form) {
    const url = new URL(options.url);
    assert.ok(origin, "Unexpected network request");
    try {
      const result = await fetch(new URL(url.pathname + url.search, origin), {
        method: form ? "POST" : options.method,
        headers: form
          ? options.header
          : { ...options.header, "Content-Type": "application/json" },
        body: form || (options.data && JSON.stringify(options.data)),
      });
      const raw = await result.text();
      options.success({
        statusCode: result.status,
        data: form ? raw : raw && JSON.parse(raw),
      });
    } catch (err) {
      options.fail(err);
    }
  }
  wx.request = (options) => request(options);
  wx.uploadFile = (options) => {
    const form = new FormData();
    form.append(
      options.name,
      new Blob([readFileSync(options.filePath)], { type: "image/png" }),
      "pet.png",
    );
    return request(options, form);
  };
  return {
    wx,
    actions,
    toasts,
    storage,
    use() {
      global.wx = wx;
      global.getCurrentPages = () => [];
    },
  };
}

module.exports = {
  page,
  tap,
  input,
  device,
  dist: resolve(__dirname, "../dist/local/app"),
};
