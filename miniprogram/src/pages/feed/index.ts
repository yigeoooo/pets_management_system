import {
  account,
  api,
  env,
  go,
  Input,
  Items,
  signIn,
  Tap,
  warn,
} from "../../api/client";
import { Post, formatPost } from "../../api/types";
type Card = ReturnType<typeof formatPost> & { coverHeight: number };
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
Page({
  activeRequest: undefined as object | undefined,
  owner: "",
  fromDetail: false,
  data: {
    logged: false,
    local: env.local,
    loginName: "",
    kind: "share",

    columns: columnsFor([]),
    items: [] as Card[],
    loading: false,
    failed: false,
    end: false,
    busy: false,
  },
  onShow() {
    const owner = account()?.token || "";
    const changed = owner !== this.owner;
    this.owner = owner;
    this.setData({ logged: !!owner });
    if (changed || !owner) {
      this.activeRequest = undefined;
      this.setData({ columns: columnsFor([]), items: [], end: false, loading: false, failed: false });
    }
    const keep = this.fromDetail && !changed && this.data.items.length;
    this.fromDetail = false;
    if (owner && !keep) return this.load(true);
  },
  display(cards: Card[]) {
    this.setData({
      columns: columnsFor(this.data.kind === "share" ? cards : []),
      items: cards,
    });
  },
  async load(reset: boolean) {
    if (!reset && (this.data.loading || this.data.end || !this.data.items.length)) return;
    this.retryReset = reset;
    const request = {};
    this.activeRequest = request;
    const previous = reset ? [] : this.data.items;
    this.setData({ loading: true, failed: false });
    try {
      const before = previous.length ? "&before=" + previous[previous.length - 1].id : "";
      const result = await api<Items<Post>>("/posts?kind=" + this.data.kind + before);
      if (request !== this.activeRequest) return;
      const cards = result.items.map((p, i) => ({
        ...formatPost(p),
        coverHeight: [432, 328, 384][(previous.length + i) % 3],
      }));
      this.display(previous.concat(cards));
      this.setData({ end: cards.length < 20 });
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
      if (account()) await this.load(true);
    } finally {
      wx.stopPullDownRefresh();
    }
  },
  nameInput(e: Input) {
    this.setData({ loginName: e.detail.value });
  },
  async login(e: Tap) {
    if (this.data.busy) return;
    this.setData({ busy: true });
    try {
      await signIn(
        e.currentTarget.dataset.local
          ? this.data.loginName.trim() || "neighbour"
          : undefined,
      );
      await this.onShow();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ busy: false });
    }
  },
  tab(e: Tap) {
    if (this.data.kind === e.currentTarget.dataset.kind) return;
    this.display([]);
    this.setData({
      kind: e.currentTarget.dataset.kind,

      end: false,
    });
    return this.load(true);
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
        changed: (p: Post) => this.display(this.data.items.map(card =>
          card.id === id ? { ...formatPost(p), coverHeight: card.coverHeight } : card)),
        removed: () => this.display(this.data.items.filter(card => card.id !== id)),
      },
    });
  },
  compose() {
    go("compose", { kind: this.data.kind });
  },
});
