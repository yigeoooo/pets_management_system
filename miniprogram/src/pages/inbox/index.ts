import { showFeedback } from "../../api/feedback";
import { api, account, go, absolute, Input, loginRequired, Items, Tap, warn } from "../../api/client";
import { Conversation } from "../../api/types";
const categories = [
  { key: "likes", label: "收到的赞", icon: "thumb-up" },
  { key: "friends", label: "新的好友", icon: "address-book" },
  { key: "comments", label: "评论和 @", icon: "chat-bubble-smile" },
  { key: "sent-comments", label: "发出的评论", icon: "chat" },
];
Page({
  sequence: 0,
  data: {
    loading: false, failed: false,
    items: [] as Conversation[],
    categories, counts: {} as Record<string, number>,
    searchOpen: false, query: "",
    me: 0,
    deleteId: 0, deleteKind: "",
  },
  touchStartX: 0,
  touchStartY: 0,
  refreshTimer: undefined as ReturnType<typeof setInterval> | undefined,
  onShow() {
    clearInterval(this.refreshTimer);
    if (account()) this.refreshTimer = setInterval(() => this.refresh(false), 20000);
    return this.refresh(true);
  },
  onHide() { ++this.sequence; clearInterval(this.refreshTimer); },
  onUnload() { this.onHide(); },
  async refresh(initial: boolean) {
    const seq = this.sequence = (this.sequence || 0) + 1;
    const user = account()?.user_id || 0;
    if (user !== this.data.me)
      this.setData({ me: user, items: [], counts: {}, query: "", searchOpen: false, deleteId: 0, deleteKind: "" });
    this.setData({ loading: initial && !!user, failed: false });
    if (!user) return;
    try {
      const [c, n] = await Promise.all([
        api<Items<Conversation>>("/conversations").catch(async (e) => {
          if ((await api<{ ban_reason?: string }>("/me")).ban_reason)
            return { items: [] };
          throw e;
        }),
        api<Record<string, number>>("/notifications/unread"),
      ]);
      if (seq !== this.sequence || account()?.user_id !== user) return;
      this.setData({
        me: user,
        items: c.items.map(row => ({ ...row, avatar: absolute(row.peer_avatar_url || ""),
          when: row.last_message_at?.slice(5, 16).replace("T", " ") || "" })),
        counts: n,
      });
    } catch (e) {
      if (seq === this.sequence) this.setData({ failed: true });
    } finally {
      if (seq === this.sequence) this.setData({ loading: false });
    }
  },
  toggleSearch() { this.setData({ searchOpen: !this.data.searchOpen, query: "" }); },
  filterChats(e: Input) { this.setData({ query: e.detail.value.trim() }); },
  directory() { if (loginRequired()) go("friends"); },
  activity(e: Tap) { if (loginRequired()) go("activity", { group: e.currentTarget.dataset.group }); },
  sentComments() { if (loginRequired()) go("outgoing-comments"); },
  chat(e: Tap) {
    if (this.data.deleteId) {
      this.setData({ deleteId: 0 });
      return;
    }
    go("chat", {
      peer: e.currentTarget.dataset.peer,
      id: e.currentTarget.dataset.id,
    });
  },
  revealDelete(e: Tap) {
    this.setData({ deleteId: Number(e.currentTarget.dataset.id), deleteKind: e.currentTarget.dataset.type || "conversation" });
  },
  touchStart(e: WechatMiniprogram.TouchEvent) {
    this.touchStartX = e.changedTouches[0]?.clientX || 0;
    this.touchStartY = e.changedTouches[0]?.clientY || 0;
  },
  touchEnd(e: WechatMiniprogram.TouchEvent) {
    const end = e.changedTouches[0]?.clientX || 0;
    const id = Number(e.currentTarget.dataset.id);
    const dx = Math.abs(end - this.touchStartX);
    if (dx > 36 && dx > Math.abs((e.changedTouches[0]?.clientY || 0) - this.touchStartY)) {
      this.setData({ deleteId: id, deleteKind: e.currentTarget.dataset.type || "conversation" });
    }
  },
  async hide(e: Tap) {
    const id = Number(e.currentTarget.dataset.id);
    try {
      await api("/conversations/" + id + "/inbox", "DELETE");
      this.sequence = (this.sequence || 0) + 1;
      showFeedback(this, "会话已删除");
      this.setData({
        items: this.data.items.filter(item => item.id !== id),
        loading: false,
        deleteId: 0,
      });
    } catch (error) {
      warn(error);
    }
  },
});
