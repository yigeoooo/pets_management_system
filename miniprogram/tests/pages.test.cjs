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

test("composer restores the draft and retries only the unsuccessful image", async () => {
  const user = device();
  user.use();
  const client = require("../dist/local/app/api/client.js");
  client.remember({ user_id: 8, token: "owner" });
  wx.request = options => options.success({ statusCode: 200, data: { items: [] } });
  const draft = page("compose");
  await draft.onLoad({});
  draft.field(input("title", "三张合照"));
  wx.chooseMedia = async () => ({ tempFiles: ["a", "b", "c"].map(tempFilePath => ({ tempFilePath })) });
  const calls = [];
  wx.uploadFile = options => {
    calls.push(options.filePath);
    if (options.filePath === "b" && calls.length === 2) return options.fail({});
    options.success({ statusCode: 201, data: JSON.stringify({ id: options.filePath, url: "/img/" + options.filePath }) });
  };
  await draft.add();
  assert.deepEqual(draft.data.photos.map(p => p.state), ["ready", "failed", "ready"]);
  await draft.submit();
  assert.equal(user.toasts.pop(), "请重试或移除上传失败的图片");
  draft.onUnload();
  const restored = page("compose");
  await restored.onLoad({});
  assert.equal(restored.data.title, "三张合照");
  await restored.retry(tap({ key: restored.data.photos[1].key }));
  assert.deepEqual(calls, ["a", "b", "c", "b"]);
  assert.deepEqual(restored.data.photos.map(p => p.id), ["a", "b", "c"]);
  restored.remove(tap({ key: restored.data.photos[0].key }));
  assert.deepEqual(restored.data.photos.map(p => p.id), ["b", "c"]);
});

test("feed keeps both columns and the second page after opening a post", async () => {
  const user = device();
  user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 8, token: "owner" });
  let calls = 0;
  wx.request = options => {
    const next = new URL(options.url).searchParams.get("before");
    const items = Array.from({ length: next ? 1 : 20 }, (_, i) => ({
      id: next ? 1 : 21 - i, body: "正文", title: "标题",
      images: i % 2 ? ["/cat.jpg"] : [], created_at: "2026-01-01",
    }));
    calls++;
    options.success({ statusCode: 200, data: { items } });
  };
  const feed = page("feed");
  await feed.onShow();
  await feed.onReachBottom();
  const indices = feed.data.columns.flatMap(column => column.cards);
  assert.equal(new Set(indices).size, 21);
  assert.ok(feed.data.columns.every(column => column.cards.length));
  feed.open(tap({ id: 1 }));
  await feed.onShow();
  assert.equal(calls, 2);
  assert.equal(feed.data.items.at(-1).id, 1);
});

test("a fresh feed renders a returned text-only post and ignores an older response", async () => {
  const user = device();
  user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 1, token: "owner" });
  const feed = page("feed");
  // Exercise a fresh runtime instance with only its methods and reactive data.
  for (const name of Object.keys(feed)) {
    if (name !== "data" && typeof feed[name] !== "function") delete feed[name];
  }
  const pending = [];
  wx.request = options => pending.push(options);
  const first = feed.onShow();
  const refresh = feed.load(true);
  const post = { id: 2, kind: "share", title: "刘沐冬", body: "这是一只三花猫",
    author_name: "yigeoooo", images: [], created_at: "2026-12-08T22:14:40+08:00" };
  pending[1].success({ statusCode: 200, data: { items: [post] } });
  await refresh;
  pending[0].success({ statusCode: 200, data: { items: [] } });
  await first;
  assert.equal(feed.data.items[feed.data.columns[0].cards[0]].title, post.title);
  assert.equal(feed.data.loading, false);
  assert.equal(feed.data.failed, false);
});

test("profile shows both kinds of authored posts and opens the author's detail", async () => {
  const user = device();
  user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 1, token: "owner" });
  const routes = [];
  wx.request = opts => {
    const url = new URL(opts.url);
    routes.push(url.pathname + url.search);
    const items = ["adoption", "share"].map((kind, i) => ({
      id: i + 1, kind, created_at: "2026-12-08", images: [], moderation_state: "pending",
    }));
    const data = url.pathname === "/api/me" ? { user_id: 1 } :
      { items: url.pathname === "/api/pets" ? [] : items };
    opts.success({ statusCode: 200, data });
  };
  const me = page("me");
  await me.onShow();
  assert.ok(routes.includes("/api/posts?mine=1"));
  assert.equal(me.data.section, "posts");
  const view = readFileSync(dist + "/pages/me/index.wxml", "utf8");
  for (const section of ["pets", "posts"]) {
    const handler = view.match(new RegExp('data-section="' + section + '" bindtap="(\\w+)"'))?.[1];
    assert.ok(handler && !(handler in me.data), "tab event has its own handler name");
    me[handler](tap({ section }));
    assert.equal(me.data.section, section);
  }
  assert.deepEqual(me.data.posts.map(p => p.kind), ["adoption", "share"]);
  me.openPost(tap({ id: 1 }));
  assert.equal(user.actions.at(-1), "/pages/post/index?id=1&mine=1");
});
