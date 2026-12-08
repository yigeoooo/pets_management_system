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
Page({
  data: {
    logged: false,
    local: env.local,
    loginName: "",
    kind: "share",
    mine: false,
    items: [] as ReturnType<typeof formatPost>[],
    end: false,
    busy: false,
  },
  onShow() {
    this.setData({ logged: !!account() });
    if (account()) return this.load(true);
    this.setData({ items: [], mine: false, end: false });
  },
  async load(reset: boolean) {
    const { kind, mine, items } = this.data;
    try {
      const before = reset ? "" : "&before=" + items[items.length - 1].id;
      const result = await api<Items<Post>>(
        "/posts?kind=" + kind + "&mine=" + Number(mine) + before,
      );
      if (kind === this.data.kind && mine === this.data.mine)
        this.setData({
          items: [...(reset ? [] : items), ...result.items.map(formatPost)],
          end: result.items.length < 20,
        });
    } catch (e) {
      warn(e);
      this.setData({ logged: !!account() });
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
    this.setData({
      kind: e.currentTarget.dataset.kind,
      mine: false,
      items: [],
      end: false,
    });
    return this.load(true);
  },
  mine() {
    this.setData({ mine: !this.data.mine, items: [], end: false });
    return this.load(true);
  },
  onReachBottom() {
    if (!this.data.end && this.data.items.length) this.load(false);
  },
  open(e: Tap) {
    go("post", {
      id: e.currentTarget.dataset.id,
      mine: Number(this.data.mine),
    });
  },
  compose() {
    go("compose", { kind: this.data.kind });
  },
});
