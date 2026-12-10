import { absolute, api, go, Items, Tap, warn } from "../../api/client";
import { showFeedback } from "../../api/feedback";
interface Activity {
  id: number; kind: string; actor_id: number; actor_name: string; avatar_url: string;
  post_id: number; comment_id: number; message_id: number; conversation_id: number; report_id: number;
  created_at: string; detail: string; excerpt: string; images: string[];
}
const titles: Record<string,string> = { likes: "收到的赞", friends: "新的好友", comments: "评论和 @", system: "系统消息" };
const labels: Record<string,string> = { like: "赞了你的帖子", comment: "评论了你的帖子或回复", mention: "提到了你",
  friend_request: "申请加你为好友", friend_accepted: "接受了好友申请" };
Page({
  sequence: 0,
  data: { group: "", items: [] as Activity[], end: false, loading: false, failed: false, deleteId: 0 },
  onLoad(q) {
    const group = q.group && titles[q.group] ? q.group : "system";
    this.setData({ group });
    wx.setNavigationBarTitle({ title: titles[group] });
  },
  onShow() { return this.load(true); },
  onReachBottom() { if (!this.data.end && !this.data.loading) return this.load(false); },
  retry() { return this.load(!this.data.items.length); },
  async load(reset: boolean) {
    const seq = this.sequence = (this.sequence || 0) + 1;
    const old = reset ? [] : this.data.items;
    this.setData({ loading: true, failed: false });
    try {
      const before = old.length ? "&before=" + old[old.length - 1].id : "";
      const r = await api<Items<Activity>>("/notifications?group=" + this.data.group + before);
      if (seq !== this.sequence) return;
      const items = r.items.map(n => ({ ...n, avatar: absolute(n.avatar_url), cover: absolute(n.images?.[0] || ""),
        day: n.created_at.slice(5,16).replace("T"," "), label: n.detail || labels[n.kind] || titles.system }));
      this.setData({ items: old.concat(items), end: items.length < 40 });
    } catch (e) { if (seq === this.sequence) this.setData({ failed: true }); }
    finally { if (seq === this.sequence) this.setData({ loading: false }); }
  },
  open(e: Tap) {
    const n = this.data.items.find(row => row.id === Number(e.currentTarget.dataset.id));
    if (!n) return;
    if (n.message_id) go("chat", { id: n.conversation_id, peer: n.actor_id, message: n.message_id });
    else if (n.kind === "report_request") go("review", { tab: "reports" });
    else if (n.kind === "review_request" && n.post_id) go("post", { id: n.post_id, admin: 1 });
    else if (n.post_id) go("post", { id: n.post_id, comment: n.comment_id || "", mine: n.kind === "moderation" ? 1 : "" });
    else if (this.data.group === "friends") go("person", { id: n.actor_id });
  },
  directory() { go("friends"); },
  async acceptFriend(e: Tap) {
    try {
      await api("/friend-requests/" + e.currentTarget.dataset.id, "PUT", { status: "accepted" });
      this.setData({ items: this.data.items.filter(item => !(item.kind === "friend_request" && item.actor_id === Number(e.currentTarget.dataset.id))) });
      showFeedback(this, "已添加好友");
    } catch (error) { warn(error); }
  },
  chat(e: Tap) { go("chat", { peer: e.currentTarget.dataset.peer }); },
  reveal(e: Tap) { this.setData({ deleteId: Number(e.currentTarget.dataset.id) }); },
  async hide(e: Tap) {
    const id = Number(e.currentTarget.dataset.id);
    try {
      await api("/notifications/" + id, "DELETE");
      ++this.sequence;
      this.setData({ items: this.data.items.filter(row => row.id !== id), deleteId: 0, loading: false });
      showFeedback(this, "通知已删除");
    } catch (e) { warn(e); }
  },
});
