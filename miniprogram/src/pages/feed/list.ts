import {
  account,
  api,
  go,
  Items,
  Input,
  loginRequired,
  Tap,
} from "../../api/client";
import { Post, formatPost } from "../../api/types";
import { coordinateCity, regionCity } from "../../api/location";
type Card = ReturnType<typeof formatPost> & { coverHeight: number };
const sortOptions = [
  { label: "随机", value: "random" },
  { label: "最新", value: "latest" },
  { label: "最多赞", value: "likes" },
  { label: "最多评论", value: "comments" },
];
function columnsFor(cards: Card[]) {
  const columns = [{ side: "left", cards: [] as number[] }, { side: "right", cards: [] as number[] }];
  const heights = [0, 0];
  for (const [index, card] of cards.entries()) {
    const side = heights[0] <= heights[1] ? 0 : 1;
    columns[side].cards.push(index);
    heights[side] += (card.photos.length ? card.coverHeight : Math.min(4, Math.ceil(card.body.length / 12)) * 38 + 32) + 132;
  }
  return columns;
}
export function registerFeed(kind: string) {
Page({
  activeRequest: undefined as object | undefined,
  owner: "",
  fromDetail: false,
  data: {
    logged: false,
    kind,
    mode: "discover",
    city: "",
    cityName: "", manualCity: false,
    search: "",
    searching: false, query: "", sort: "random", sortLabel: "随机",
    sortOptions, locating: false,
    seed: "",
    nextCursor: "",

    columns: columnsFor([]),
    items: [] as Card[],
    loading: false,
    failed: false,
    end: false,
  },
  onLoad() { void this.locate(false); },
  onShow() {
    const owner = account()?.token || "";
    const changed = owner !== this.owner;
    this.owner = owner;
    this.setData({ logged: !!owner });
    if (changed) {
      this.activeRequest = undefined;
      this.setData({ columns: columnsFor([]), items: [], end: false, loading: false, failed: false });
    }
    const keep = this.fromDetail && !changed && this.data.items.length;
    this.fromDetail = false;
    if (!keep) return this.load(true);
  },
  display(cards: Card[]) {
    this.setData({
      columns: columnsFor(cards),
      items: cards,
    });
  },
  async load(reset: boolean) {
    if (!reset && (this.data.loading || this.data.end)) return;
    this.retryReset = reset;
    const request = {};
    this.activeRequest = request;
    const previous = reset ? [] : this.data.items;
    if (reset) this.setData({ seed: Math.random().toString(36).slice(2) + Date.now(), nextCursor: "" });
    this.setData({ loading: true, failed: false });
    try {
      const params = ["kind=" + this.data.kind, "sort=" + this.data.sort];
      if (this.data.mode === "city" && this.data.city) params.push("city=" + encodeURIComponent(this.data.city));
      if (this.data.query) params.push("q=" + encodeURIComponent(this.data.query));
      if (this.data.sort === "random") params.push("seed=" + this.data.seed);
      if (!reset && this.data.nextCursor) params.push("after=" + encodeURIComponent(this.data.nextCursor));
      const result = await api<Items<Post> & { next_cursor?: string }>("/posts?" + params.join("&"));
      if (request !== this.activeRequest) return;
      const cards = result.items.map((p, i) => ({
        ...formatPost(p),
        coverHeight: [432, 328, 384][(previous.length + i) % 3],
      }));
      const seen = new Set(previous.map(card => card.id));
      this.display(previous.concat(cards.filter(card => !seen.has(card.id))));
      this.setData({ end: !result.next_cursor, nextCursor: result.next_cursor || "" });
    } catch (e) {
      if (request === this.activeRequest) this.setData({ failed: true, logged: !!account() });
    } finally {
      if (request === this.activeRequest) this.setData({ loading: false });
    }
  },
  retry() {
    return this.load(this.retryReset || !this.data.items.length);
  },
  retryReset: true,
  async onPullDownRefresh() {
    try {
      await this.load(true);
    } finally {
      wx.stopPullDownRefresh();
    }
  },
  resetFeed() {
    this.display([]);
    this.setData({ end: false });
    return this.load(true);
  },
  switchMode(e: Tap) {
    const mode = e.currentTarget.dataset.mode;
    if (mode === "city" && !this.data.city) return this.locate(true);
    this.wantCity = false;
    if (mode === this.data.mode) return;
    this.setData({ mode });
    return this.resetFeed();
  },
  sortPosts(e: WechatMiniprogram.CustomEvent<{ value: string }>) {
    const selected = sortOptions.find(option => option.value === e.detail.value);
    if (!selected || selected.value === this.data.sort) return;
    this.setData({ sort: selected.value, sortLabel: selected.label });
    return this.resetFeed();
  },
  toggleSearch() {
    this.setData({ searching: !this.data.searching, search: "" });
    if (!this.data.searching && this.data.query) return this.searchPosts();
  },
  input(e: Input) { this.setData({ search: e.detail.value }); },
  searchPosts() {
    this.setData({ query: this.data.search.trim() });
    return this.resetFeed();
  },
  async locate(select: boolean) {
    if (select) this.wantCity = true;
    if (this.data.locating) return;
    this.setData({ locating: true });
    try {
      const location = await wx.getLocation({ type: "gcj02" });
      const city = await coordinateCity(location.latitude, location.longitude);
      this.setData({ city, cityName: city });
      if (this.wantCity) {
        this.setData({ mode: "city" });
        await this.resetFeed();
      }
    } catch {
      this.setData({ manualCity: true });
      if (this.wantCity) wx.showToast({ title: "点击“选择城市”浏览同城帖子", icon: "none" });
    } finally { this.wantCity = false; this.setData({ locating: false }); }
  },
  wantCity: false,
  selectCity(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) {
    const city = regionCity(e.detail.value);
    if (!city) return;
    this.setData({ mode: "city", city, cityName: city });
    return this.resetFeed();
  },
  onReachBottom() {
    return this.load(false);
  },
  open(e: Tap) {
    const id = Number(e.currentTarget.dataset.id);
    this.fromDetail = true;
    wx.navigateTo({
      url: "/pages/post/index?id=" + id,
      events: {
        changed: (p: Post) => {
          if (p.author_hidden || p.posts_public === false) {
            this.display(this.data.items.filter(card => card.id !== id));
            return;
          }
          const old = this.data.items.find(card => card.id === id);
          if (old && p.pin_order !== old.pin_order) this.fromDetail = false;
          this.display(this.data.items.map(card =>
            card.id === id ? { ...formatPost(p), coverHeight: card.coverHeight } : card));
        },
        removed: () => this.display(this.data.items.filter(card => card.id !== id)),
        hidden: () => this.display(this.data.items.filter(card => card.id !== id)),
      },
    });
  },
  compose() {
    if (!loginRequired()) return;
    go("compose", { kind: this.data.kind });
  },
});
}
