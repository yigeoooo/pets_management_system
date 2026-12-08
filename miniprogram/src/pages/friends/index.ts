import { api, account, go, Items, Input, Tap, warn } from "../../api/client";
import { Profile, FriendRequest } from "../../api/types";
Page({
  data: {
    me: 0,
    friends: [] as Profile[],
    requests: [] as FriendRequest[],
    results: [] as Profile[],
    blocks: [] as Profile[],
    q: "",
  },
  async onShow() {
    const user = account()?.user_id || 0;
    if (user !== this.data.me)
      this.setData({
        me: user,
        friends: [],
        requests: [],
        results: [],
        blocks: [],
        q: "",
      });
    if (!user) return;
    try {
      const [f, r, b] = await Promise.all([
        api<Items<Profile>>("/friendships"),
        api<Items<FriendRequest>>("/friend-requests"),
        api<Items<Profile>>("/blocks"),
      ]);
      if (account()?.user_id !== user) return;
      this.setData({
        me: user,
        friends: f.items,
        requests: r.items,
        blocks: b.items,
      });
    } catch (e) {
      warn(e);
    }
  },
  input(e: Input) {
    this.setData({ q: e.detail.value });
  },
  async search() {
    try {
      const r = await api<Items<Profile>>(
        "/users?q=" + encodeURIComponent(this.data.q),
      );
      this.setData({ results: r.items });
      if (!r.items.length)
        wx.showToast({ title: "没有找到用户", icon: "none" });
    } catch (e) {
      warn(e);
    }
  },
  open(e: Tap) {
    go("person", { id: e.currentTarget.dataset.id });
  },
  async respond(e: Tap) {
    const d = e.currentTarget.dataset;
    try {
      await api("/friend-requests/" + d.id, "PUT", { status: d.status });
      await this.onShow();
    } catch (e) {
      warn(e);
    }
  },
});
