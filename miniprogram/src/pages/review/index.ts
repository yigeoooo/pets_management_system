import { api, Items, Tap, warn, absolute, errorText } from "../../api/client";
import { Profile, reviewLabels } from "../../api/types";
interface Row {
  id: number;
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
}
const tabs = [
  { id: "posts", name: "全部帖子" },
  { id: "pending", name: "待审投稿" },
  { id: "reports", name: "举报" },
  { id: "users", name: "用户" },
  { id: "history", name: "操作记录" },
];
const endpoints: Record<string, string> = {
  posts: "/moderation/posts",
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
  data: {
    allowed: false,
    tabs,
    tab: "posts",
    items: [] as (Row & { stateLabel: string })[],
    more: false,
    error: "",
    busy: false,
  },
  async onShow() {
    this.setData({ allowed: false, items: [], error: "" });
    try {
      if (!(await api<Profile>("/me")).can_moderate) {
        wx.switchTab({ url: "/pages/me/index" });
        return;
      }
      this.setData({ allowed: true });
      await this.load(false);
    } catch (e) {
      this.setData({ error: errorText(e) });
    }
  },
  onHide() {
    this.setData({ allowed: false, items: [] });
  },
  async tab(e: Tap) {
    this.setData({ tab: e.currentTarget.dataset.id, items: [], more: false });
    await this.load(false);
  },
  async load(append: boolean) {
    const tab = this.data.tab;
    let url = endpoints[tab];
    const old = append ? this.data.items : [];
    if (append && old.length)
      url +=
        (url.includes("?") ? "&" : "?") + "before=" + old[old.length - 1].id;
    try {
      const r = await api<Items<Row>>(url);
      if (this.data.tab !== tab || !this.data.allowed) return;
      const rows = r.items.map((x) => ({
        ...x,
        public_images: (x.public_images || []).map(absolute),
        images: (x.images || []).map(absolute),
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
        more: tab !== "reports" && rows.length === 30,
        error: "",
      });
    } catch (e) {
      this.setData({ items: [], error: errorText(e) });
    }
  },
  async more() {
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
      const r = await wx.showModal({
        title: actions[decision],
        editable: true,
        placeholderText: "填写处理原因",
      });
      if (!r.confirm) return;
      const reason = (r.content || "").trim();
      if (!reason) throw Error("请填写处理原因");
      const path =
        tab === "reports"
          ? "/moderation/"
          : tab === "users"
            ? "/moderation/users/"
            : "/moderation/posts/";
      await api(path + id, "PUT", { decision, reason, version });
      await this.load(false);
    } catch (e) {
      warn(e);
      await this.load(false);
    } finally {
      this.setData({ busy: false });
    }
  },
});
