import {
  api,
  account,
  absolute,
  forget,
  go,
  Items,
  Tap,
  warn,
} from "../../api/client";
import { Profile, Pet, Post, formatPost } from "../../api/types";
Page({
  profileRequest: undefined as object | undefined,
  postRequest: undefined as object | undefined,
  data: {
    p: null as Profile | null, pets: [] as Pet[], avatar: "",
    section: "posts", posts: [] as ReturnType<typeof formatPost>[],
    loading: false, failed: false, end: false, profileFailed: false, signedIn: false,
  },
  async onShow() {
    const request = {};
    this.profileRequest = request;
    this.postRequest = undefined;
    const user = account()?.user_id;
    this.setData({ signedIn: !!user, profileFailed: false });
    if (!user || this.data.p?.user_id !== user) {
      this.setData({ p: null, pets: [], posts: [], avatar: "", section: "posts", end: false, failed: false, loading: false });
    }
    if (!user) return;
    try {
      const p = await api<Profile>("/me");
      if (this.profileRequest !== request) return;
      this.setData({ p, avatar: absolute(p.avatar_url) });
      if (p.ban_reason) {
        this.setData({ pets: [], posts: [], end: true, loading: false, failed: false });
        return;
      }
      await Promise.all([this.loadPosts(true), this.loadPets(request)]);
    } catch (e) {
      if (this.profileRequest === request) this.setData({ profileFailed: true });
    }
  },
  async loadPets(request: object) {
    try {
      const { items } = await api<Items<Pet>>("/pets");
      if (this.profileRequest !== request) return;
      this.setData({ pets: items });
    } catch (e) {
      if (this.profileRequest === request) warn(e);
    }
  },
  async loadPosts(reset: boolean) {
    if (!reset && (this.data.loading || this.data.end || this.data.failed)) return;
    const request = {};
    this.postRequest = request;
    const previous = reset ? [] : this.data.posts;
    const before = previous.length ? "&before=" + previous[previous.length - 1].id : "";
    this.setData({ loading: true, failed: false });
    try {
      const result = await api<Items<Post>>("/posts?mine=1" + before);
      if (this.postRequest !== request) return;
      this.setData({ posts: previous.concat(result.items.map(formatPost)), end: result.items.length < 20 });
    } catch (e) {
      if (this.postRequest === request) this.setData({ failed: true });
    } finally {
      if (this.postRequest === request) this.setData({ loading: false });
    }
  },
  retryPosts() {
    return this.loadPosts(true);
  },
  onReachBottom() {
    if (this.data.section === "posts" && this.data.p && !this.data.p.ban_reason) return this.loadPosts(false);
  },
  selectSection(e: Tap) {
    const next = e.currentTarget.dataset.section;
    if (next === "posts" || next === "pets") this.setData({ section: next });
  },
  openPost(e: Tap) {
    go("post", { id: e.currentTarget.dataset.id, mine: 1 });
  },
  edit() {
    go("edit-profile");
  },
  pet(e: Tap) {
    go("pet", { id: e.currentTarget.dataset.id || 0 });
  },
  review() {
    go("review");
  },
  home() {
    wx.switchTab({ url: "/pages/feed/index" });
  },
  async logout() {
    try {
      await api("/auth/logout", "POST");
      forget();
      wx.reLaunch({ url: "/pages/feed/index" });
    } catch (e) {
      warn(e);
    }
  },
});
