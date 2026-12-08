import {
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
import { Message, Conversation, Post } from "../../api/types";
interface History extends Items<Message> {
  status: string;
  initiator_id: number;
}
function nonce() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const n = Math.floor(Math.random() * 16);
    return (c === "x" ? n : (n & 3) | 8).toString(16);
  });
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
    sending: false,
    error: "",
    more: false,
  },
  visible: false,
  timer: undefined as ReturnType<typeof setTimeout> | undefined,
  retry: 0,
  key: "",
  loading: false,
  onLoad(q) {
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
      const suffix = rows.length
        ? older
          ? "?before=" + rows[0].id
          : "?after=" + rows[rows.length - 1].id
        : "";
      const r = await api<History>(
        "/conversations/" + this.data.id + "/messages" + suffix,
      );
      const all = new Map(rows.map((m) => [m.id, m]));
      r.items.forEach((m) =>
        all.set(m.id, { ...m, images: m.images.map(absolute) }),
      );
      this.setData({
        items: [...all.values()].sort((a, b) => a.id - b.id),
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
  input(e: Input) {
    this.key = "";
    this.setData({ text: e.detail.value });
  },
  async add() {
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
  },
  async send() {
    if (this.data.sending) return;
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
        },
      );
      this.key = "";
      this.setData({
        id: r.conversation_id,
        status: r.status,
        text: "",
        photos: [],
        post: 0,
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
  post(e: Tap) {
    go("post", { id: e.currentTarget.dataset.id });
  },
  preview(e: Tap) {
    wx.previewImage({
      urls: e.currentTarget.dataset.urls,
      current: e.currentTarget.dataset.src,
    });
  },
  async report(e: Tap) {
    try {
      const r = await wx.showModal({
        title: "举报消息",
        editable: true,
        placeholderText: "填写原因",
      });
      if (r.confirm) {
        await api("/reports", "POST", {
          kind: "message",
          target_id: e.currentTarget.dataset.id,
          reason: r.content,
        });
        wx.showToast({ title: "已提交" });
      }
    } catch (e) {
      warn(e);
    }
  },
});
