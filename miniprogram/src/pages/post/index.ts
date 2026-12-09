import {
  account,
  api,
  absolute,
  choosePhotos,
  confirm,
  go,
  Input,
  Items,
  Photo,
  Tap,
  warn,
  errorText,
} from "../../api/client";
import { Post, Comment, formatPost } from "../../api/types";
Page({
  data: {
    id: 0,
    me: 0,
    mine: false,
    p: null as ReturnType<typeof formatPost> | null,
    comments: [] as Comment[],
    more: false,
    text: "",
    reply: 0,
    photos: [] as Photo[],
    error: "",
    busy: false,
  },
  onLoad(q) {
    this.setData({
      id: Number(q.id),
      mine: q.mine === "1",
      me: account()?.user_id || 0,
    });
  },
  onShow() {
    return this.refresh();
  },
  async refresh() {
    try {
      const p = await api<Post>(
        (this.data.mine ? "/me/posts/" : "/posts/") + this.data.id,
      );
      this.setData({ p: formatPost(p), error: "" });
      this.getOpenerEventChannel?.()?.emit?.("changed", p);
      if (!p.closed && p.published_no !== 0) await this.comments(false);
      else this.setData({ comments: [] });
    } catch (e) {
      this.setData({ error: errorText(e), p: null });
    }
  },
  async comments(append: boolean) {
    const prev = append ? this.data.comments : [];
    const last = prev[prev.length - 1];
    const r = await api<Items<Comment>>(
      "/posts/" +
        this.data.id +
        "/comments" +
        (last ? "?before=" + last.id : ""),
    );
    this.setData({
      comments: prev.concat(
        r.items.map((c) => ({ ...c, images: c.images.map(absolute) })),
      ),
      more: r.items.length === 40,
    });
  },
  async older() {
    try {
      await this.comments(true);
    } catch (e) {
      warn(e);
    }
  },
  async like() {
    const p = this.data.p;
    if (!p) return;
    try {
      await api("/posts/" + p.id + "/like", p.liked ? "DELETE" : "PUT");
      await this.refresh();
    } catch (e) {
      warn(e);
    }
  },
  async status(e: Tap) {
    const p = this.data.p;
    if (!p) return;
    try {
      if (!(await confirm("确认修改这条领养帖的状态？"))) return;
      await api("/adoptions/" + p.id + "/status", "PUT", {
        status: e.currentTarget.dataset.status,
        version: p.version,
      });
    } catch (e) {
      warn(e);
    }
    await this.refresh();
  },
  author() {
    const p = this.data.p;
    if (p) go("person", { id: p.author_id });
  },
  chat() {
    const p = this.data.p;
    if (p) go("chat", { peer: p.author_id, post: p.id });
  },
  edit() {
    go("compose", { id: this.data.id });
  },
  async remove() {
    try {
      if (await confirm("删除后将无法重新开放这条帖子。")) {
        await api("/posts/" + this.data.id, "DELETE");
        this.getOpenerEventChannel?.()?.emit?.("removed");
        wx.navigateBack();
      }
    } catch (e) {
      warn(e);
    }
  },
  write(e: Input) {
    this.setData({ text: e.detail.value });
  },
  reply(e: Tap) {
    this.setData({ reply: e.currentTarget.dataset.id || 0 });
  },
  async add() {
    try {
      this.setData({
        photos: this.data.photos.concat(
          await choosePhotos(4 - this.data.photos.length),
        ),
      });
    } catch (e) {
      warn(e);
    }
  },
  async send() {
    if (this.data.busy) return;
    this.setData({ busy: true });
    try {
      await api("/posts/" + this.data.id + "/comments", "POST", {
        body: this.data.text,
        parent_id: this.data.reply || null,
        media_ids: this.data.photos.map((p) => p.id),
      });
      this.setData({ text: "", reply: 0, photos: [] });
      await this.refresh();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ busy: false });
    }
  },
  async delComment(e: Tap) {
    try {
      if (await confirm("删除这条评论？")) {
        await api(
          "/posts/" + this.data.id + "/comments/" + e.currentTarget.dataset.id,
          "DELETE",
        );
        await this.refresh();
      }
    } catch (e) {
      warn(e);
    }
  },
  preview(e: Tap) {
    wx.previewImage({
      urls: e.currentTarget.dataset.urls,
      current: e.currentTarget.dataset.src,
    });
  },
  async report() {
    try {
      const r = await wx.showModal({
        title: "举报帖子",
        editable: true,
        placeholderText: "填写原因",
      });
      if (r.confirm) {
        await api("/reports", "POST", {
          kind: "post",
          target_id: this.data.id,
          reason: r.content,
        });
        wx.showToast({ title: "已提交" });
      }
    } catch (e) {
      warn(e);
    }
  },
});
