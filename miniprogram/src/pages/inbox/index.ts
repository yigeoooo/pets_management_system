import { api, account, go, Items, Tap, warn } from "../../api/client";
import { Conversation } from "../../api/types";
interface Notice {
  id: number;
  kind: string;
  post_id: number;
  actor_id: number;
  detail?: string;
}
const labels: Record<string, string> = {
  comment: "收到了新评论",
  friend_request: "收到了好友申请",
  friend_accepted: "好友申请已接受",
  adoption_request: "领养提醒",
  adoption_update: "领养状态更新",
};
Page({
  data: {
    items: [] as Conversation[],
    notices: [] as (Notice & { label: string })[],
    me: 0,
  },
  async onShow() {
    const user = account()?.user_id || 0;
    if (user !== this.data.me)
      this.setData({ me: user, items: [], notices: [] });
    if (!user) return;
    try {
      const [c, n] = await Promise.all([
        api<Items<Conversation>>("/conversations").catch(async (e) => {
          if ((await api<{ ban_reason?: string }>("/me")).ban_reason)
            return { items: [] };
          throw e;
        }),
        api<Items<Notice>>("/notifications"),
      ]);
      if (account()?.user_id !== user) return;
      this.setData({
        me: user,
        items: c.items,
        notices: n.items.map((x) => ({
          ...x,
          label: x.detail || labels[x.kind],
        })),
      });
    } catch (e) {
      warn(e);
    }
  },
  chat(e: Tap) {
    go("chat", {
      peer: e.currentTarget.dataset.peer,
      id: e.currentTarget.dataset.id,
    });
  },
  notice(e: Tap) {
    const d = e.currentTarget.dataset;
    if (d.kind === "moderation") {
      wx.showModal({ title: "审核通知", content: d.detail, showCancel: false });
      return;
    }
    if (d.post) go("post", { id: d.post });
    else wx.switchTab({ url: "/pages/friends/index" });
  },
});
