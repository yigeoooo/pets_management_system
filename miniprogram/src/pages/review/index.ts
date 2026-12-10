import { showFeedback } from "../../api/feedback";
import { api, Items, Tap, Input, go, warn, absolute, errorText } from "../../api/client";
import { Profile, reviewLabels } from "../../api/types";
interface Row {
  id: number;
  pin_order?: number;
  public_images?: string[];
  title?: string;
  content?: string;
  body?: string;
  nickname?: string;
  images?: string[];
  reason?: string;
  decision_version?: number;
  account_version?: number;
  moderation_state?: string;
  closed?: boolean;
  deleted?: boolean;
  ban_reason?: string;
  action?: string;
  adoption_city?: string;
  adoption_requirements?: string;
  evidence_images?: string[];
  reason_codes?: string[];
  target_user_id?: number;
  target_nickname?: string;
  post_id?: number;
  reason_summary?: string;
}
const tabs = [
  { id: "posts", name: "全部帖子" },
  { id: "pins", name: "置顶帖子" },
  { id: "pending", name: "待审投稿" },
  { id: "reports", name: "举报" },
  { id: "users", name: "用户" },
  { id: "history", name: "操作记录" },
];
const endpoints: Record<string, string> = {
  posts: "/moderation/posts",
  pins: "/moderation/pins",
  pending: "/moderation/posts?pending=1",
  reports: "/moderation",
  users: "/moderation/users",
  history: "/moderation/history",
};
const actions: Record<string, string> = {
  approve: "通过",
  reject: "退回",
  close: "关闭帖子",
  restore: "解除下架",
  dismiss: "驳回举报",
  hide: "隐藏内容",
  ban: "封禁账号",
  unban: "解封账号",
};
Page({
  onLoad(query) {
    if (query.tab === "reports") this.setData({ tab: "reports" });
  },
  request: 0,
  data: {
    q: "", query: "", loading: true,
    pinKind: "share", rankId: 0, rank: "",
    allowed: false,
    tabs,
    tab: "posts",
    items: [] as (Row & { stateLabel: string })[],
    more: false,
    error: "",
    busy: false,
  },
  async onShow() {
    const request = this.request = (this.request || 0) + 1;
    this.setData({ allowed: false, items: [], error: "", loading: true });
    try {
      const me = await api<Profile>("/me");
      if (request !== this.request) return;
      if (!me.can_moderate) {
        wx.switchTab({ url: "/pages/me/index" });
        return;
      }
      this.setData({ allowed: true });
      await this.load(false);
    } catch (e) {
      if (request === this.request) this.setData({ error: errorText(e), loading: false });
    }
  },
  onHide() {
    ++this.request;
    this.setData({ allowed: false, items: [] });
  },
  async selectTab(e: Tap) {
    this.setData({ tab: e.currentTarget.dataset.id, items: [], more: false, q: "", query: "", rankId: 0 });
    await this.load(false);
  },
  input(e: Input) { this.setData({ q: e.detail.value }); },
  selectBoard(e: Tap) {
    this.setData({ pinKind: e.currentTarget.dataset.kind, items: [], rankId: 0 });
    return this.load(false);
  },
  editRank(e: Tap) {
    this.setData({ rankId: Number(e.currentTarget.dataset.id), rank: String(e.currentTarget.dataset.rank) });
  },
  rankInput(e: Input) { this.setData({ rank: e.detail.value }); },
  closeRank() { this.setData({ rankId: 0 }); },
  saveRank() {
    const order = Number(this.data.rank);
    if (!Number.isInteger(order) || order <= 0 || order > 2147483647) {
      warn(Error("请输入有效的正整数编号"));
      return;
    }
    return this.updatePin(this.data.rankId, false, order);
  },
  togglePin(e: Tap) {
    return this.updatePin(Number(e.currentTarget.dataset.id), !!e.currentTarget.dataset.rank);
  },
  async updatePin(id: number, remove: boolean, order?: number) {
    if (!id || this.data.busy) return;
    this.setData({ busy: true });
    try {
      await api("/moderation/posts/" + id + "/pin", remove ? "DELETE" : "PUT", order === undefined ? undefined : { order });
      this.closeRank();
      showFeedback(this, remove ? "已取消置顶" : order ? "置顶编号已更新" : "已在本板块置顶");
      await this.load(false);
    } catch (e) { warn(e); }
    finally { this.setData({ busy: false }); }
  },
  search() {
    this.setData({ query: this.data.q.trim(), items: [], more: false });
    return this.load(false);
  },
  user(e: Tap) { go("review-user", { id: e.currentTarget.dataset.id }); },
  reportedUser(e: Tap) { go("review-user", { id: e.currentTarget.dataset.id }); },
  detail(e: Tap) { go("post", { id: e.currentTarget.dataset.id, admin: 1 }); },
  async load(append: boolean) {
    if (append && this.data.loading) return;
    const seq = this.request = (this.request || 0) + 1;
    this.setData({ loading: true, error: "" });
    const tab = this.data.tab;
    let url = endpoints[tab];
    if ((tab === "users" || tab === "posts") && this.data.query) url += "?q=" + encodeURIComponent(this.data.query);
    if (tab === "pins") url += "?kind=" + this.data.pinKind;
    const old = append ? this.data.items : [];
    if (append && old.length)
      url +=
        (url.includes("?") ? "&" : "?") + "before=" + old[old.length - 1].id;
    try {
      const r = await api<Items<Row>>(url);
      if (seq !== this.request || this.data.tab !== tab || !this.data.allowed) return;
      const rows = r.items.map((x) => ({
        ...x,
        reason_summary: (x.reason_codes || []).join("、"),
        public_images: (x.public_images || []).map(absolute),
        images: (x.images || []).map(absolute),
        evidence_images: (x.evidence_images || []).map(absolute),
        stateLabel: x.deleted
          ? "作者已删除"
          : x.closed
            ? "已下架"
            : reviewLabels[x.moderation_state || ""] ||
              actions[x.action || ""] ||
              "",
      }));
      this.setData({
        items: [...old, ...rows],
        more: tab !== "reports" && tab !== "pins" && rows.length === 30,
        error: "",
      });
    } catch (e) {
      if (seq === this.request) this.setData({ error: errorText(e) });
    } finally {
      if (seq === this.request) this.setData({ loading: false });
    }
  },
  async loadMore() {
    await this.load(true);
  },
  preview(e: Tap) {
    const d = e.currentTarget.dataset;
    wx.previewImage({ current: d.src, urls: d.urls });
  },
  async decide(e: Tap) {
    if (this.data.busy) return;
    const { id, decision, version } = e.currentTarget.dataset;
    const tab = this.data.tab;
    this.setData({ busy: true });
    try {
      const row = this.data.items.find(item => item.id === Number(id));
      let prompt = actions[decision];
      if (tab === "reports" && decision === "hide") {
        if (row?.target_user_id) prompt = "封禁被举报账号";
        else if (row?.post_id) prompt = "下架并通知帖子作者";
      }
      const reason = await this.selectComponent("#reason").ask(prompt);
      if (!reason) return;
      const path =
        tab === "reports"
          ? "/moderation/"
          : tab === "users"
            ? "/moderation/users/"
            : "/moderation/posts/";
      await api(path + id, "PUT", { decision, reason, version });
      showFeedback(this, prompt + "成功");
      await this.load(false);
    } catch (e) {
      warn(e);
      await this.load(false);
    } finally {
      this.setData({ busy: false });
    }
  },
});
