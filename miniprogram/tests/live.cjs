const test = require("node:test");
const assert = require("node:assert/strict");
const { page, tap, input, device } = require("./runtime.cjs");
const { account } = require("../dist/local/app/api/client.js");
const origin = process.env.TEST_ORIGIN;

async function login(user, name) {
  user.use();
  const me = page("me");
  me.nameInput(input("name", name));
  await me.login(tap({ local: true }));
  assert.ok(me.data.signedIn);
  return account().user_id;
}

async function compose(user, kind, title) {
  const draft = page("compose");
  await draft.onLoad({ kind });
  draft.field(input("title", title));
  draft.field(input("body", "今天的记录"));
  if (kind === "adoption") draft.field(input("city", "杭州"));
  draft.pet({ detail: { value: "0" } });
  await draft.add();
  await draft.submit();
  const match = /post\/index\?id=(\d+)&mine=1$/.exec(user.actions.at(-1));
  assert.ok(match, JSON.stringify(user.toasts));
  return Number(match[1]);
}

async function detail(id) {
  const post = page("post");
  post.onLoad({ id });
  await post.onShow();
  return post;
}

test("two users publish, comment, contact the owner, adopt and manage friendship", async (t) => {
  const owner = device(origin),
    guest = device(origin);
  const ownerId = await login(owner, "page_owner");
  const guestId = await login(guest, "page_guest");

  owner.use();
  const profile = page("edit-profile");
  await profile.onLoad();
  profile.field(input("nickname", "糯米的家"));
  await profile.photo();
  await profile.save();
  const pet = page("pet");
  await pet.onLoad({});
  pet.field(input("name", "糯米"));
  await pet.add();
  await pet.add();
  await pet.save();
  const me = page("me");
  await me.onShow();
  assert.equal(me.data.p.nickname, "糯米的家");
  assert.equal(me.data.pets[0].name, "糯米");

  const share = await compose(owner, "share", "糯米晒太阳");
  guest.use();
  const feed = page("feed");
  await feed.onShow();
  const entry = feed.data.items.find((x) => x.id === share);
  assert.equal(entry.title, "糯米晒太阳");
  assert.equal(entry.pet.name, "糯米");
  const img = await fetch(new URL(new URL(entry.photos[0]).pathname, origin));
  assert.equal(img.status, 200);
  assert.match(img.headers.get("content-type"), /^image\//);
  const sharePage = await detail(share);
  sharePage.write(input("text", "🐾"));
  await sharePage.add();
  await sharePage.send();
  await sharePage.like();
  assert.equal(sharePage.data.threads[0].root.body, "🐾");
  assert.equal(sharePage.data.threads[0].root.images.length, 1);
  assert.equal(sharePage.data.p.like_count, 1);

  owner.use();
  const ownerShare = await detail(share);
  ownerShare.startReply(tap({ id: ownerShare.data.threads[0].root.id }));
  ownerShare.write(input("text", "谢谢"));
  await ownerShare.send();
  assert.ok(ownerShare.data.threads[0].replies[0].parent_id);
  ownerShare.commentAuthor(tap({ id: ownerShare.data.threads[0].root.author_id }));
  assert.equal(owner.actions.at(-1), "/pages/person/index?id=" + guestId);
  const editor = page("compose");
  await editor.onLoad({ id: share });
  editor.field(input("title", "午后日记"));
  await editor.submit();
  await ownerShare.refresh();
  assert.equal(ownerShare.data.p.title, "午后日记");

  const listing = await compose(owner, "adoption", "给糯米找个家");
  guest.use();
  const listings = page("adoptions");
  await listings.onShow();
  assert.ok(listings.data.items.some((x) => x.id === listing));
  const adoption = await detail(listing);
  adoption.chat();
  assert.match(
    guest.actions.at(-1),
    new RegExp("peer=" + ownerId + "&post=" + listing),
  );
  const chat = page("chat");
  chat.onLoad({ peer: ownerId, post: listing });
  t.after(() => chat.onUnload());
  await chat.onShow();
  chat.input(input("text", "可以见见糯米吗"));
  await chat.send();
  chat.onHide();
  assert.equal(chat.data.status, "pending");
  assert.equal(chat.data.items[0].post_id, listing);

  owner.use();
  const inbox = page("inbox");
  t.after(() => inbox.onUnload());
  await inbox.onShow();
  const conversation = inbox.data.items.find((x) => x.peer_id === guestId);
  assert.equal(conversation.unread_count, 1);
  const reply = page("chat");
  reply.onLoad({ peer: guestId, id: conversation.id });
  t.after(() => reply.onUnload());
  await reply.onShow();
  await reply.respond(tap({ action: "accept" }));
  reply.input(input("text", "周末可以"));
  await reply.add();
  await reply.send();
  reply.onHide();
  await inbox.onShow();
  assert.equal(inbox.data.items[0].unread_count, 0);
  const listingPage = await detail(listing);
  await listingPage.status(tap({ status: "adopted" }));

  guest.use();
  await chat.history();
  assert.equal(chat.data.items.at(-1).body, "周末可以");
  assert.ok(chat.data.items.at(-1).avatar_url);
  chat.openSender(tap({ id: chat.data.items.at(-1).sender_id }));
  assert.equal(guest.actions.at(-1), "/pages/person/index?id=" + ownerId);
  assert.equal(chat.data.items.at(-1).images.length, 1);
  await adoption.refresh();
  assert.equal(adoption.data.p.label, "已领养");
  await listings.onShow();
  assert.ok(!listings.data.items.some((x) => x.id === listing));
  const friends = page("friends");
  friends.input(input("q", "糯米的家"));
  await friends.search();
  assert.equal(friends.data.results[0].user_id, ownerId);
  const person = page("person");
  person.onLoad({ id: ownerId });
  await person.onShow();
  assert.equal(person.data.pets[0].name, "糯米");
  assert.equal(person.data.pets[0].thumbnails.length, 2);
  await person.act(tap({ op: "friend" }));
  owner.use();
  const contacts = page("friends");
  await contacts.onShow();
  assert.ok(contacts.data.requests.some((x) => x.requester_id === guestId));
  await contacts.respond(tap({ id: guestId, status: "accepted" }));
  assert.equal(contacts.data.friends[0].user_id, guestId);
  await ownerShare.remove();
  await ownerShare.refresh();
  assert.equal(ownerShare.data.p, null);
  await me.logout();
  assert.equal(account(), undefined);
  assert.deepEqual(owner.toasts, []);
  assert.deepEqual(guest.toasts, []);
});
