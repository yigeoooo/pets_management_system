const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { page, tap, input, device, dist } = require("./runtime.cjs");

test("every registered page and WXML event resolves in the built package", () => {
  const app = JSON.parse(readFileSync(dist + "/app.json"));
  for (const path of app.pages) {
    const instance = page(path.split("/")[1]);
    const view = readFileSync(dist + "/" + path + ".wxml", "utf8");
    for (const match of view.matchAll(/(?:bind|catch):?\w+="(\w+)"/g)) {
      assert.equal(
        typeof instance[match[1]],
        "function",
        path + " " + match[1],
      );
    }
  }
});

test("composer keeps draft on validation and upload errors", async () => {
  const user = device();
  user.use();
  const draft = page("compose");
  await draft.submit();
  assert.equal(user.toasts.pop(), "请填写标题");
  draft.field(input("title", "花花"));
  wx.uploadFile = (opts) => opts.fail({});
  await draft.add();
  assert.equal(user.toasts.pop(), "图片上传失败");
  assert.equal(draft.data.title, "花花");
  assert.equal(draft.data.busy, false);
});

test("chat retries a lost response with the same message ID", async () => {
  const user = device();
  user.use();
  const chat = page("chat");
  chat.onLoad({ peer: "12" });
  chat.input(input("text", "你好"));
  const keys = [];
  wx.request = (opts) => {
    keys.push(opts.data.client_id);
    opts.fail({});
  };
  await chat.send();
  await chat.send();
  assert.ok(keys[0]);
  assert.equal(keys[0], keys[1]);
  assert.equal(chat.data.text, "你好");
  assert.equal(chat.data.sending, false);
});

test("lost or expired session removes private tab contents", async () => {
  const user = device();
  user.use();
  const client = require("../dist/local/app/api/client.js");
  const inbox = page("inbox"),
    friends = page("friends");
  inbox.setData({ me: 3, items: [{ id: 1 }], notices: [{}] });
  friends.setData({ me: 3, results: [{}], friends: [{}] });
  client.remember({ user_id: 3, token: "old" });
  wx.request = (opts) =>
    opts.success({ statusCode: 401, data: { error: "登录已过期" } });
  await assert.rejects(client.api("/me"), /过期/);
  assert.equal(user.actions.at(-1), "/pages/feed/index");
  await inbox.onShow();
  await friends.onShow();
  assert.equal(
    inbox.data.items.length +
      inbox.data.notices.length +
      friends.data.results.length +
      friends.data.friends.length,
    0,
  );
});

test("late response from previous account cannot expire the new account", async () => {
  const user = device();
  user.use();
  const client = require("../dist/local/app/api/client.js");
  let pending;
  wx.request = (opts) => {
    pending = opts;
  };
  client.remember({ user_id: 3, token: "old" });
  const request = client.api("/me");
  client.remember({ user_id: 4, token: "new" });
  pending.success({ statusCode: 401, data: {} });
  await assert.rejects(request, /账号已变更/);
  assert.equal(client.account().user_id, 4);
});
test("ordinary accounts opening the admin URL see no queue", async () => {
  const user = device();
  user.use();
  const review = page("review");
  const requests = [];
  wx.request = (opts) => {
    requests.push(new URL(opts.url).pathname);
    opts.success({ statusCode: 200, data: { can_moderate: false } });
  };
  await review.onShow();
  assert.deepEqual(requests, ["/api/me"]);
  assert.equal(review.data.allowed, false);
  assert.equal(user.actions.at(-1), "/pages/me/index");
});

test("admin page sends the selected account, decision, version and reason", async () => {
  const user = device();
  user.use();
  const review = page("review");
  const updates = [];
  wx.request = (opts) => {
    if (opts.method === "PUT")
      updates.push([new URL(opts.url).pathname, opts.data]);
    opts.success({
      statusCode: 200,
      data: opts.url.endsWith("/me") ? { can_moderate: true } : { items: [] },
    });
  };
  await review.onShow();
  assert.equal(review.data.allowed, true);
  await review.tab(tap({ id: "users" }));
  await review.decide(tap({ id: 2, version: 1, decision: "ban" }));
  assert.deepEqual(updates, [
    [
      "/api/moderation/users/2",
      { decision: "ban", reason: "重复发布", version: 1 },
    ],
  ]);
  review.onHide();
  assert.equal(review.data.allowed, false);
});
