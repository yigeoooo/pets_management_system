import { absolute, api, errorText, go, Items, Tap } from "../../api/client";
import { Comment, Post, Profile, formatPost } from "../../api/types";

Page({
  sequence: 0,
  data: {
    id: 0, section: "posts", profile: null as Profile | null, avatar: "", day: "",
    posts: [] as ReturnType<typeof formatPost>[], comments: [] as (Comment & { post_id: number })[],
    loading: true, error: "", more: false,
  },
  onLoad(q) { this.setData({ id: Number(q.id) }); },
  onShow() { return this.refresh(); },
  onHide() {
    ++this.sequence;
    this.setData({ profile: null, posts: [], comments: [] });
  },
  async refresh() {
    const seq = this.sequence = (this.sequence || 0) + 1;
    this.setData({ loading: true, error: "" });
    try {
      const p = await api<Profile & { created_at: string }>("/moderation/users/" + this.data.id);
      if (seq !== this.sequence) return;
      this.setData({ profile: p, avatar: absolute(p.avatar_url), day: p.created_at.slice(0, 10) });
      await this.load(false);
    } catch (e) {
      if (seq === this.sequence) this.setData({ error: errorText(e), loading: false });
    }
  },
  select(e: Tap) {
    const section = e.currentTarget.dataset.section;
    if (section === this.data.section) return;
    this.setData({ section, posts: [], comments: [], more: false });
    return this.load(false);
  },
  async load(append: boolean) {
    if (append && (this.data.loading || !this.data.more)) return;
    const seq = this.sequence = (this.sequence || 0) + 1;
    const { section, posts, comments, id } = this.data;
    const rows = section === "posts" ? posts : comments;
    const cursor = append && rows.length ? "?before=" + rows[rows.length - 1].id : "";
    const path = "/moderation/users/" + id + "/" + section + cursor;
    this.setData({ loading: true, error: "" });
    try {
      if (section === "posts") {
        const { items } = await api<Items<Post>>(path);
        if (seq === this.sequence) this.setData({ posts: (append ? posts : []).concat(items.map(formatPost)), more: items.length === 30 });
      } else {
        const { items } = await api<Items<Comment & { post_id: number }>>(path);
        if (seq === this.sequence) this.setData({ comments: (append ? comments : []).concat(items.map(c => ({ ...c, images: c.images.map(absolute) }))), more: items.length === 30 });
      }
    } catch (e) {
      if (seq === this.sequence) this.setData({ error: errorText(e) });
    } finally {
      if (seq === this.sequence) this.setData({ loading: false });
    }
  },
  retry() { return this.data.profile ? this.load(this.data.more) : this.refresh(); },
  onReachBottom() { return this.load(true); },
  post(e: Tap) { go("post", { id: e.currentTarget.dataset.id, admin: 1 }); },
});
