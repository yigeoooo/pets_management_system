import { api, account, go, loginRequired, Items, Input, Tap, warn } from "../../api/client";
import { Profile, FriendRequest } from "../../api/types";
Page({
  sequence: 0,
  data: {
    loading: false, failed: false, searching: false,
    me: 0,
    friends: [] as Profile[],
    requests: [] as FriendRequest[],
    results: [] as Profile[],
    blocks: [] as Profile[],
    q: "",
  },
  async onShow() {
    const seq = this.sequence = (this.sequence || 0) + 1;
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
    this.setData({ loading: !!user, failed: false });
    if (!user) return;
    try {
      const [f, r, b] = await Promise.all([
        api<Items<Profile>>("/friendships"),
        api<Items<FriendRequest>>("/friend-requests"),
        api<Items<Profile>>("/blocks"),
      ]);
      if (seq !== this.sequence || account()?.user_id !== user) return;
      this.setData({
        me: user,
        friends: f.items,
        requests: r.items,
        blocks: b.items,
      });
    } catch (e) {
      if (seq === this.sequence) this.setData({ failed: true });
    } finally {
      if (seq === this.sequence) this.setData({ loading: false });
    }
  },
  input(e: Input) {
    this.setData({ q: e.detail.value });
  },
  async search() {
    if (!loginRequired() || this.data.searching) return;
    this.setData({ searching: true });
    try {
      const r = await api<Items<Profile>>(
        "/users?q=" + encodeURIComponent(this.data.q),
      );
      this.setData({ results: r.items });
      if (!r.items.length)
        wx.showToast({ title: "没有找到用户", icon: "none" });
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ searching: false });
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
