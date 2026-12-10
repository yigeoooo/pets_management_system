import {
  api,
  account,
  absolute,
  confirm,
  go,
  loginRequired,
  Tap,
  warn,
} from "../../api/client";
import { ProfileWithPets, formatProfilePet, Post, formatPost, Visit } from "../../api/types";
import { Items } from "../../api/client";
import { displayRegion } from "../../api/location";
Page({
  data: { loading: true, failed: false, id: 0, p: null as ProfileWithPets | null, me: 0, avatar: "",
    followBusy: false, pets: [] as ReturnType<typeof formatProfilePet>[],
    posts: [] as ReturnType<typeof formatPost>[], history: [] as Visit[], section: "posts", visibleSections: [] as string[] },
  onLoad(q) {
    this.setData({ id: Number(q.id), me: account()?.user_id || 0 });
  },
  async onShow() {
    this.setData({ loading: true, failed: false });
    try {
      const p = await api<ProfileWithPets>("/users/" + this.data.id + "?include=pets");
      const [postResult, historyResult] = await Promise.all([
        p.posts_public ? api<Items<Post>>("/users/" + this.data.id + "/posts") : Promise.resolve({ items: [] }),
        p.history_public ? api<{ items: Visit[] }>("/users/" + this.data.id + "/history") : Promise.resolve({ items: [] }),
      ]);
      const sections = [
        ...(p.posts_public ? ["posts"] : []),
        ...(p.pets_public ? ["pets"] : []),
        ...(p.history_public ? ["history"] : []),
      ];
      this.setData({ p: { ...p, city: displayRegion(p.city) }, pets: (p.pets || []).map(formatProfilePet),
        posts: postResult.items.map(formatPost), history: historyResult.items,
        visibleSections: sections, section: sections[0] || "", avatar: absolute(p.avatar_url), me: account()?.user_id || 0 });
    } catch (e) {
      this.setData({ failed: true });
      warn(e);
    } finally {
      this.setData({ loading: false });
    }
  },
  chat() {
    if (!loginRequired()) return;
    go("chat", { peer: this.data.id });
  },
  selectSection(e: Tap) { this.setData({ section: e.currentTarget.dataset.section }); },
  openPost(e: Tap) { go("post", { id: e.currentTarget.dataset.id }); },
  openHistory(e: Tap) {
    const item = this.data.history.find(row => row.id === Number(e.currentTarget.dataset.id));
    if (!item) return;
    if (item.unavailable) { wx.showToast({ title: "帖子已隐藏、下架或删除", icon: "none" }); return; }
    go("post", { id: item.id });
  },
  reportUser() {
    if (!loginRequired()) return;
    go("report", { kind: "user", id: this.data.id, name: this.data.p?.nickname || "用户" });
  },
  async toggleFollow() {
    const p = this.data.p;
    if (!p || this.data.followBusy || !loginRequired()) return;
    this.setData({ followBusy: true });
    try {
      await api("/users/" + this.data.id + "/follow", p.following ? "DELETE" : "PUT");
      await this.onShow();
    } catch (e) { warn(e); }
    finally { this.setData({ followBusy: false }); }
  },
  async act(e: Tap) {
    if (!loginRequired()) return;
    const { id } = this.data;
    const op = e.currentTarget.dataset.op;
    try {
      if (op === "friend")
        await api("/users/" + id + "/friend-request", "POST");
      else if (op === "remove") {
        if (!(await confirm("解除好友关系？"))) return;
        await api("/friendships/" + id, "DELETE");
      } else if (op === "block") {
        if (!(await confirm("屏蔽后将停止好友申请和私信。"))) return;
        await api("/users/" + id + "/block", "POST");
      } else await api("/users/" + id + "/block", "DELETE");
      await this.onShow();
    } catch (e) {
      warn(e);
    }
  },
});
