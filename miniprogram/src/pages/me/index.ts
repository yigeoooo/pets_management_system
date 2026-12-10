import {
  api,
  account,
  absolute,
  choosePhotos,
  forget,
  env,
  Input,
  go,
  Items,
  signIn,
  Tap,
  warn,
} from "../../api/client";
import { Profile, Pet, Post, formatPost, formatProfilePet } from "../../api/types";
import { Visit, profileSections } from "../../api/types";
import { displayRegion } from "../../api/location";
import { showFeedback } from "../../api/feedback";
Page({
  profileRequest: undefined as object | undefined,
  postRequest: undefined as object | undefined,
  historyRequest: undefined as object | undefined,
  historyCursor: null as string | null,
  data: {
    local: env.local, loginName: "", loggingIn: false,
    reminders: [] as { id: string; label: string }[],
    subscribing: false,
    p: null as Profile | null, pets: [] as ReturnType<typeof formatProfilePet>[], avatar: "", cover: "",
    section: "posts", posts: [] as ReturnType<typeof formatPost>[],
    history: [] as Visit[], historyMore: false, historyLoading: false, historyFailed: false,
    visibilityDialog: false, visibilitySaving: false,
    visibilitySelection: [] as string[], profileSections,
    petsLoading: false, petsFailed: false, loading: false, failed: false, end: false, profileFailed: false, signedIn: false,
  },
  async onShow() {
    const request = {};
    this.profileRequest = request;
    this.postRequest = undefined;
    this.historyRequest = undefined;
    this.historyCursor = null;
    const user = account()?.user_id;
    this.setData({ signedIn: !!user, profileFailed: false, petsFailed: false, historyMore: false, historyLoading: false,
      historyFailed: false, visibilityDialog: false, visibilitySaving: false });
    if (!user || this.data.p?.user_id !== user) {
      this.setData({ p: null, petsLoading: false, pets: [], posts: [], history: [], historyMore: false, avatar: "", cover: "", section: "posts", end: false, failed: false, loading: false });
    }
    if (!user) return;
    try {
      const p = await api<Profile>("/me");
      if (this.profileRequest !== request) return;
      const byId = new Map<string, string[]>();
      const labels: Record<string, string> = { message: "私信", comment: "评论", like: "点赞" };
      for (const [kind, id] of Object.entries(p.reminder_templates || {})) {
        byId.set(id, [...(byId.get(id) || []), labels[kind]]);
      }
      this.setData({
        p: { ...p, city: displayRegion(p.city) }, avatar: absolute(p.avatar_url), cover: absolute(p.cover_url),
        visibilitySelection: profileSections.filter(item => p[item.setting]).map(item => item.key),
        reminders: Array.from(byId, ([id, kinds]) => ({ id, label: kinds.join("、") })),
      });
      if (p.ban_reason) {
        this.setData({ pets: [], posts: [], end: true, loading: false, failed: false });
        return;
      }
      await Promise.all([this.loadPosts(true), this.loadPets(request), this.loadHistory(true)]);
    } catch (e) {
      if (this.profileRequest === request) this.setData({ profileFailed: true });
    }
  },
  async loadPets(request: object) {
    this.setData({ petsLoading: true, petsFailed: false });
    try {
      const { items } = await api<Items<Pet>>("/pets");
      if (this.profileRequest !== request) return;
      this.setData({ pets: items.map(formatProfilePet) });
    } catch (e) {
      if (this.profileRequest === request) { this.setData({ petsFailed: true }); warn(e); }
    } finally {
      if (this.profileRequest === request) this.setData({ petsLoading: false });
    }
  },
  retryPets() {
    if (this.profileRequest && !this.data.petsLoading) return this.loadPets(this.profileRequest);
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
    if (this.data.section === "history" && !this.data.historyFailed) return this.loadMoreHistory();
  },
  selectSection(e: Tap) {
    const next = e.currentTarget.dataset.section;
    if (next === "posts" || next === "pets" || next === "history") this.setData({ section: next });
  },
  async loadHistory(reset: boolean) {
    const token = account()?.token;
    if (!token || !this.data.p || this.data.p.ban_reason || this.data.historyLoading) return;
    if (!reset && !this.historyCursor) return;
    const request = {};
    this.historyRequest = request;
    const old = reset ? [] : this.data.history;
    const before = reset ? "" : "?before=" + encodeURIComponent(this.historyCursor!);
    const current = () => this.historyRequest === request && account()?.token === token;
    this.setData({ historyLoading: true, historyFailed: false });
    try {
      const result = await api<{ items: Visit[]; next_cursor: string | null }>("/me/history" + before);
      if (!current()) return;
      this.historyCursor = result.next_cursor;
      this.setData({ history: old.concat(result.items), historyMore: !!result.next_cursor });
    } catch (e) { if (current()) this.setData({ historyFailed: true }); }
    finally { if (current()) this.setData({ historyLoading: false }); }
  },
  loadMoreHistory() { return this.loadHistory(false); },
  retryHistory() { return this.loadHistory(!this.historyCursor); },
  openVisit(e: Tap) {
    const item = this.data.history.find(row => row.id === Number(e.currentTarget.dataset.id));
    if (!item) return;
    if (item.unavailable) { wx.showToast({ title: "该帖子已隐藏、下架或删除", icon: "none" }); return; }
    go("post", { id: item.id });
  },
  showVisibility() {
    const p = this.data.p;
    if (!p || this.data.visibilitySaving) return;
    this.setData({
      visibilitySelection: profileSections.filter(item => p[item.setting]).map(item => item.key),
      visibilityDialog: true,
    });
  },
  closeVisibility() { this.setData({ visibilityDialog: false }); },
  changeVisibility(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) {
    this.setData({ visibilitySelection: e.detail.value });
  },
  async saveVisibility() {
    const request = this.profileRequest;
    const token = account()?.token;
    if (!token || !this.data.p || this.data.visibilitySaving) return;
    const current = () => this.profileRequest === request && account()?.token === token;
    const selected = new Set(this.data.visibilitySelection);
    const update = {
      posts_public: selected.has("posts"),
      pets_public: selected.has("pets"),
      history_public: selected.has("history"),
    };
    this.setData({ visibilitySaving: true });
    try {
      const p = await api<Profile>("/me/visibility", "PUT", update);
      if (!current()) return;
      this.setData({ p: { ...p, city: displayRegion(p.city) }, visibilityDialog: false });
      showFeedback(this, "主页权限已更新");
    } catch (e) { if (current()) warn(e); }
    finally { if (current()) this.setData({ visibilitySaving: false }); }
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
  async changeCover() {
    try {
      const [photo] = await choosePhotos(1);
      const p = this.data.p;
      if (!photo || !p) return;
      await api("/me", "PUT", {
        nickname: p.nickname,
        city: p.city,
        bio: p.bio,
        avatar_id: p.avatar_id,
        cover_id: photo.id,
        accepts_strangers: p.accepts_strangers,
      });
      this.setData({ cover: photo.url, p: { ...p, cover_id: photo.id, cover_url: photo.url } });
    } catch (e) {
      warn(e);
    }
  },
  nameInput(e: Input) {
    this.setData({ loginName: e.detail.value });
  },
  async login(e: Tap) {
    if (this.data.loggingIn) return;
    this.setData({ loggingIn: true });
    try {
      await signIn(e.currentTarget.dataset.local ? this.data.loginName.trim() || "neighbour" : undefined);
      await this.onShow();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ loggingIn: false });
    }
  },
  review() {
    go("review");
  },
  async subscribe(e: Tap) {
    if (this.data.subscribing) return;
    const owner = account()?.token;
    const id = String(e.currentTarget.dataset.id);
    this.setData({ subscribing: true });
    try {
      const result = await wx.requestSubscribeMessage({ tmplIds: [id] });
      if (result[id] !== "accept") {
        wx.showToast({ title: "未订阅此次提醒", icon: "none" });
        return;
      }
      if (account()?.token !== owner) return;
      await api("/me/subscriptions", "POST", { templates: [id] });
      wx.showToast({ title: "已订阅下次提醒", icon: "success" });
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ subscribing: false });
    }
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
