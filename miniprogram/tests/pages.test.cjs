const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { page, tap, input, device, dist } = require("./runtime.cjs");

test("publishing keeps the chosen place and city without a geocoder key", async () => {
  const user = device(); user.use();
  const compose = page("compose");
  wx.chooseLocation = async () => ({ name: "宠物公园", address: "浙江省杭州市西湖区", latitude: 30, longitude: 120 });
  let requests = 0;
  wx.request = options => { requests++; options.success({statusCode:503, data:{error:"missing key"}}); };
  await compose.chooseLocation();
  assert.equal(compose.data.locationCity, "浙江省/杭州市");
  assert.equal(requests, 0);
  wx.chooseLocation = async () => ({ name: "宠物公园", address: "西湖区文一路", latitude: 30, longitude: 120 });
  await compose.chooseLocation();
  assert.equal(requests, 1);
  assert.equal(compose.data.location, "宠物公园");
  assert.equal(compose.data.locationCity, "");
  compose.selectCity({detail:{value:["浙江省","杭州市","西湖区"]}});
  assert.equal(compose.data.locationCity, "浙江省/杭州市");
  assert.deepEqual(user.toasts, []);
});

test("feed and adoptions filter by a manually selected city when location is unavailable", async () => {
  device().use();
  wx.getLocation = async () => { throw Error("denied"); };
  for (const name of ["feed","adoptions"]) {
    const feed = page(name);
    await feed.locate(false);
    assert.equal(feed.data.manualCity, true);
    let url;
    wx.request = options => { url = new URL(options.url); options.success({statusCode:200, data:{items:[]}}); };
    await feed.selectCity({detail:{value:["重庆市","市辖区","渝北区"]}});
    assert.equal(feed.data.mode, "city");
    assert.equal(url.searchParams.get("city"), "重庆市");
  }
});

test("every registered page and WXML event resolves in the built package", () => {
  const app = JSON.parse(readFileSync(dist + "/app.json"));
  for (const path of app.pages) {
    const instance = page(path.split("/")[1]);
    const view = readFileSync(dist + "/" + path + ".wxml", "utf8");
    for (const match of view.matchAll(/(?:bind|catch):?[\w-]+="(\w+)"/g)) {
      assert.ok(!(match[1] in instance.data), path + " event collides with data: " + match[1]);
      assert.equal(
        typeof instance[match[1]],
        "function",
        path + " " + match[1],
      );
    }
  }
});

test("the shared feed markup imports its own card template", () => {
  const markup = readFileSync(dist + "/pages/feed/body.wxml", "utf8");
  assert.match(markup, /<import src="\.\/byline\.wxml"\s*\/>/);
  const cards = readFileSync(dist + "/pages/feed/byline.wxml", "utf8");
  assert.match(cards, /<template name="feed-card">/);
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
      Object.keys(inbox.data.counts).length +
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
  await review.selectTab(tap({ id: "users" }));
  review.selectComponent = selector => selector === "#reason" ? { ask: async () => "重复发布" } : null;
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
    const next = new URL(options.url).searchParams.get("after");
    const items = Array.from({ length: next ? 1 : 20 }, (_, i) => ({
      id: next ? 1 : 21 - i, body: "正文", title: "标题",
      images: i % 2 ? ["/cat.jpg"] : [], created_at: "2026-01-01",
    }));
    calls++;
    options.success({ statusCode: 200, data: { items, next_cursor: next ? null : "cursor" } });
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
  assert.match(view, /class="profile-cover" bindtap="changeCover"/);
  assert.match(view, /<pet-card wx:for="{{pets}}"/);
  const album = readFileSync(dist + "/components/pet-card/index.wxml", "utf8");
  assert.match(album, /src="{{pet.images\[0\]}}"/);
  assert.match(album, /<t-swiper .*list="{{pet.thumbnails}}"/);
  assert.match(view, /bindtap="logout"/);
  assert.match(view, /管理员工作台/);
  me.openPost(tap({ id: 1 }));
  assert.equal(user.actions.at(-1), "/pages/post/index?id=1&mine=1");
});

test("inbox supports swipe deletion and hides a conversation for this account", async () => {
  const user = device();
  user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 3, token: "owner" });
  wx.request = opts => {
    assert.equal(new URL(opts.url).pathname, "/api/conversations/9/inbox");
    assert.equal(opts.method, "DELETE");
    opts.success({ statusCode: 204, data: "" });
  };
  const inbox = page("inbox");
  inbox.setData({ items: [{ id: 9 }, { id: 10 }] });
  inbox.touchStart({ changedTouches: [{ clientX: 180 }] });
  inbox.touchEnd({ changedTouches: [{ clientX: 80 }], currentTarget: { dataset: { id: 9 } } });
  assert.equal(inbox.data.deleteId, 9);
  await inbox.hide(tap({ id: 9 }));
  assert.deepEqual(inbox.data.items, [{ id: 10 }]);
});

test("guest feed browses posts while requiring login for publishing", async () => {
  const user = device();
  user.use();
  wx.request = opts => opts.success({ statusCode: 200, data: { items: [] } });
  const feed = page("feed");
  feed.onShow();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(feed.data.logged, false);
  assert.equal(feed.data.loading, false);
  wx.showModal = options => options.success({ confirm: true });
  feed.compose();
  assert.equal(user.actions.at(-1), "/pages/me/index");
});

test("declining a WeChat reminder does not register a subscription", async () => {
  const user = device();
  user.use();
  const me = page("me");
  wx.requestSubscribeMessage = async () => ({ template: "reject" });
  let requests = 0;
  wx.request = opts => { requests++; opts.success({ statusCode: 204 }); };
  await me.subscribe(tap({ id: "template" }));
  assert.equal(requests, 0);
  wx.requestSubscribeMessage = async () => ({ template: "accept" });
  await me.subscribe(tap({ id: "template" }));
  assert.equal(requests, 1);
});

test("ranked comment pages keep nested replies together and reset the cursor when sorting", async () => {
  const user = device();
  user.use();
  const post = page("post");
  post.onLoad({ id: "12" });
  const row = (id, parent_id, author_name) => ({
    id, parent_id, thread_id: 1, reply_to_name: id === 6 ? "小五" : "", author_name, author_id: id, body: author_name,
    created_at: "2026-01-02", images: [],
  });
  const pages = [
    [row(1, null, "小猫"), row(2, 1, "小二")],
    [row(3, 1, "小三"), row(4, 1, "小四"), row(5, 1, "小五"), row(6, 5, "小六")],
  ];
  const queries = [];
  wx.request = opts => {
    queries.push(new URL(opts.url).searchParams);
    const items = pages.shift() || [];
    opts.success({ statusCode: 200, data: { items, next_cursor: pages.length ? "0:0:1:2" : null } });
  };
  await post.comments(false);
  assert.equal(queries[0].get("sort"), "likes");
  assert.equal(post.data.threads[0].root.id, 1);
  await post.older();
  assert.equal(post.data.threads.length, 1);
  const thread = post.data.threads[0];
  assert.equal(thread.root.author_name, "小猫");
  assert.deepEqual(thread.replies.map(r => [r.id, r.target]), [[2, ""], [3, ""], [4, ""], [5, ""], [6, "小五"]]);
  assert.equal(thread.visibleReplies.length, 1);
  post.foldThread({ ...tap({ id: 1 }), detail: { fold: { state: "partial" } } });
  assert.equal(post.data.threads[0].visibleReplies.length, 3);
  post.foldThread({ ...tap({ id: 1 }), detail: { fold: { state: "expanded" } } });
  assert.equal(post.data.threads[0].visibleReplies.length, 5);
  assert.equal(post.data.threads[0].expanded, true);
  post.foldThread({ ...tap({ id: 1 }), detail: { fold: { state: "collapsed" } } });
  assert.equal(post.data.threads[0].visibleReplies.length, 1);
  assert.equal(queries[1].get("after"), "0:0:1:2");
  await post.sortComments({ detail: { value: "latest" } });
  assert.equal(queries[2].get("sort"), "latest");
  assert.equal(queries[2].has("after"), false);
});

test("inbox exits its initial loading state after failure and retry", async () => {
  const user = device();
  user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 1, token: "owner" });
  const inbox = page("inbox");
  wx.request = opts => opts.fail({});
  const pending = inbox.onShow();
  assert.equal(inbox.data.loading, true);
  await pending;
  assert.equal(inbox.data.loading, false);
  assert.equal(inbox.data.failed, true);
  wx.request = opts => opts.success({ statusCode: 200, data: { items: [] } });
  await inbox.onShow();
  assert.equal(inbox.data.failed, false);
  inbox.onHide();
});

test("a notice with the same numeric ID as a conversation deletes independently", async () => {
  const user = device();
  user.use();
  const inbox = page("activity");
  inbox.setData({ items: [{ id: 7 }] });
  wx.request = opts => {
    assert.equal(new URL(opts.url).pathname, "/api/notifications/7");
    assert.equal(opts.method, "DELETE");
    opts.success({ statusCode: 204 });
  };
  await inbox.hide(tap({ id: 7, type: "notice" }));
  assert.deepEqual(inbox.data.items, []);
});

test("separate feed tabs rank, search and reset their paging state", async () => {
  const user = device(); user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 12, token: "owner" });
  const routes = [];
  wx.request = options => { routes.push(new URL(options.url)); options.success({ statusCode: 200, data: { items: [], next_cursor: null } }); };
  const feed = page("feed"), adoptions = page("adoptions");
  feed.setData({ mode: "city", city: "杭州市", query: "橘猫", sort: "likes" });
  await feed.load(true);
  const share = routes.pop();
  assert.equal(share.pathname, "/api/posts");
  assert.equal(share.searchParams.get("kind"), "share");
  assert.equal(share.searchParams.get("sort"), "likes");
  assert.equal(share.searchParams.get("city"), "杭州市");
  assert.equal(share.searchParams.get("q"), "橘猫");
  await adoptions.load(true);
  assert.equal(routes.pop().searchParams.get("kind"), "adoption");
});

test("TDesign feed dropdown changes sort and reloads from the first page", async () => {
  const user = device(); user.use();
  require("../dist/local/app/api/client.js").remember({ user_id: 12, token: "owner" });
  let request;
  wx.request = options => {
    request = new URL(options.url);
    options.success({ statusCode: 200, data: { items: [], next_cursor: null } });
  };
  const feed = page("feed");
  feed.setData({ nextCursor: "stale-cursor", end: true });
  await feed.sortPosts({ detail: { value: "comments" } });
  assert.equal(feed.data.sort, "comments");
  assert.equal(feed.data.sortLabel, "最多评论");
  assert.equal(feed.data.nextCursor, "");
  assert.equal(feed.data.end, true);
  assert.equal(request.searchParams.get("sort"), "comments");
  assert.equal(request.searchParams.has("after"), false);
});
