import { showFeedback } from "../../api/feedback";
import {
  nonce,
  api,
  absolute,
  account,
  choosePhotos,
  go,
  Items,
  Input,
  Photo,
  Tap,
  warn,
  errorText,
} from "../../api/client";
import { Message, Conversation, Post, Profile } from "../../api/types";
interface History extends Items<Message> {
  status: string;
  initiator_id: number;
}
Page({
  data: {
    me: 0,
    peer: 0,
    id: 0,
    post: 0,
    title: "",
    thumbnail: "",
    items: [] as Message[],
    status: "new",
    initiator: 0,
    text: "",
    photos: [] as Photo[],
    initialLoading: true, uploading: false, sending: false,
    error: "",
    more: false,
    sheet: false,
    keyboardHeight: 0,
    tailId: 0, mentionPeer: null as Profile | null, mentionStart: 0, mentionName: "", mentionSheet: false,
  },
  removed: new Set<number>(),
  visible: false,
  timer: undefined as ReturnType<typeof setTimeout> | undefined,
  anchor: 0,
  retry: 0,
  key: "",
  loading: false,
  onLoad(q) {
    this.anchor = Number(q.message || 0);
    this.removed = new Set<number>();
    this.setData({
      me: account()?.user_id || 0,
      peer: Number(q.peer),
      id: Number(q.id || 0),
      post: Number(q.post || 0),
    });
  },
  async onShow() {
    this.visible = true;
    try {
      if (this.data.post) {
        const p = await api<Post>("/posts/" + this.data.post);
        this.setData({
          title: p.title,
          thumbnail: absolute(p.images[0] || ""),
        });
      }
      if (!this.data.id) {
        const c = (await api<Items<Conversation>>("/conversations")).items.find(
          (x) => x.peer_id === this.data.peer,
        );
        if (c) this.setData({ id: c.id });
      }
      await this.poll();
    } catch (e) {
      this.setData({ error: errorText(e) });
    }
    this.setData({ initialLoading: false });
  },
  onHide() {
    this.visible = false;
    if (this.timer !== undefined) clearTimeout(this.timer);
  },
  onUnload() {
    this.onHide();
  },
  async history(older = false) {
    if (!this.data.id || this.loading) return;
    this.loading = true;
    try {
      const rows = this.data.items;
      const anchor = this.anchor;
      const suffix = anchor ? "?before=" + (anchor + 1) : rows.length
        ? older
          ? "?before=" + rows[0].id
          : "?after=" + rows[rows.length - 1].id
        : "";
      const r = await api<History>(
        "/conversations/" + this.data.id + "/messages" + suffix,
      );
      this.anchor = 0;
      if (anchor && !r.items.some(m => m.id === anchor)) wx.showToast({ title: "这条消息已不可查看", icon: "none" });
      const all = new Map(this.data.items.map((m) => [m.id, m]));
      r.items.forEach((m) =>
        all.set(m.id, { ...m, avatar_url: absolute(m.avatar_url || ""), images: m.images.map(absolute) }),
      );
      for (const id of this.removed) all.delete(id);
      this.setData({
        items: [...all.values()].sort((a, b) => a.id - b.id),
        tailId: [...all.values()].reduce((latest, item) => Math.max(latest, item.id), 0),
        status: r.status,
        initiator: r.initiator_id,
        error: "",
        more: older || !rows.length ? r.items.length === 50 : this.data.more,
      });
    } finally {
      this.loading = false;
    }
  },
  async poll() {
    if (this.timer !== undefined) clearTimeout(this.timer);
    try {
      await this.history();
      this.retry = 0;
    } catch (e) {
      this.retry++;
      this.setData({ error: errorText(e) });
    }
    if (this.visible)
      this.timer = setTimeout(
        () => this.poll(),
        Math.min(30000, 5000 * (1 + this.retry)),
      );
  },
  async older() {
    try {
      await this.history(true);
    } catch (e) {
      warn(e);
    }
  },
  openSender(e: Tap) {
    go("person", { id: e.currentTarget.dataset.id });
  },
  input(e: Input) {
    this.key = "";
    const text = e.detail.value;
    const cursor = e.detail.cursor ?? text.length;
    this.setData({ text, mentionStart: cursor, mentionName: text.includes("@" + this.data.mentionName + " ") ? this.data.mentionName : "" });
    if (text[cursor - 1] === "@") this.chooseMention();
  },
  async chooseMention() {
    try {
      const {items} = await api<Items<Profile>>("/friendships");
      const peer = items.find(f => f.user_id === this.data.peer);
      if (peer && this.data.text[this.data.mentionStart - 1] === "@")
        this.setData({ mentionPeer: peer, mentionSheet: true });
    } catch (e) { warn(e); }
  },
  closeMention() { this.setData({ mentionSheet: false }); },
  selectMention() {
    const {mentionPeer, mentionStart, text} = this.data;
    if (mentionPeer && text[mentionStart - 1] === "@")
      this.setData({ text: text.slice(0, mentionStart) + mentionPeer.nickname + " " + text.slice(mentionStart), mentionName: mentionPeer.nickname });
    this.closeMention();
  },
  keyboard(e: WechatMiniprogram.InputKeyboardHeightChange) {
    this.setData({ keyboardHeight: e.detail.height });
  },
  confirm() {
    return this.send();
  },
  showMedia() {
    wx.hideKeyboard();
    this.setData({ sheet: true });
  },
  closeMedia() {
    this.setData({ sheet: false });
  },
  async add() {
    if (this.data.uploading) return;
    this.setData({ sheet: false, uploading: true });
    try {
      this.setData({
        photos: this.data.photos.concat(
          await choosePhotos(4 - this.data.photos.length),
        ),
      });
      this.key = "";
    } catch (e) {
      warn(e);
    }
    this.setData({ uploading: false });
  },
  async send() {
    if (this.data.sending || this.data.uploading || (!this.data.text.trim() && !this.data.photos.length && !this.data.post)) return;
    this.setData({ sending: true });
    this.key ||= nonce();
    try {
      const r = await api<{ conversation_id: number; status: string }>(
        "/users/" + this.data.peer + "/messages",
        "POST",
        {
          body: this.data.text,
          post_id: this.data.post || null,
          media_ids: this.data.photos.map((p) => p.id),
          client_id: this.key,
          mention_ids: this.data.mentionName ? [this.data.peer] : [],
        },
      );
      this.key = "";
      this.setData({
        id: r.conversation_id,
        status: r.status,
        text: "",
        photos: [],
        mentionName: "", post: 0,
      });
      await this.history();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ sending: false });
    }
  },
  async respond(e: Tap) {
    try {
      await api(
        "/conversations/" + this.data.id + "/" + e.currentTarget.dataset.action,
        "POST",
      );
      await this.history();
    } catch (e) {
      warn(e);
    }
  },
  openPost(e: Tap) {
    go("post", { id: e.currentTarget.dataset.id });
  },
  preview(e: Tap) {
    wx.previewImage({
      urls: e.currentTarget.dataset.urls,
      current: e.currentTarget.dataset.src,
    });
  },
  async messageActions(e: Tap) {
    const id = Number(e.currentTarget.dataset.id);
    let choice: number;
    try {
      choice = (await wx.showActionSheet({ itemList: ["删除", "举报"] })).tapIndex;
    } catch { return; }
    if (choice === 1) return this.report(e);
    try {
      const confirmed = await wx.showModal({ title: "删除这条消息？", content: "仅从你的聊天记录中删除。", confirmText: "删除" });
      if (!confirmed.confirm) return;
      await api("/conversations/" + this.data.id + "/messages/" + id, "DELETE");
      this.removed.add(id);
      showFeedback(this, "私信已删除");
      const items = this.data.items.filter(message => message.id !== id);
      this.setData({ items, tailId: items[items.length - 1]?.id || 0 });
    } catch (error) {
      warn(error);
    }
  },
  async report(e: Tap) {
    try {
      const reason = await this.selectComponent("#reason").ask("举报消息");
      if (reason) {
        await api("/reports", "POST", {
          kind: "message",
          target_id: e.currentTarget.dataset.id,
          reason,
        });
        showFeedback(this, "举报已提交");
      }
    } catch (e) {
      warn(e);
    }
  },
});
