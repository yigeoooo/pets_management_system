import { account, api, go, loginRequired, Tap } from "../api/client";
const tabs = [
  { route: "feed", label: "首页" }, { route: "adoptions", label: "领养" },
  { route: "publish", label: "发布" }, { route: "inbox", label: "消息" }, { route: "me", label: "我" },
];
const timers = new WeakMap<object, ReturnType<typeof setInterval>>();
const requests = new WeakMap<object, object>();
Component({
  data: { tabs, active: "", unread: 0 },
  lifetimes: { detached() { this.stop(); } },
  pageLifetimes: { show() { this.start(); }, hide() { this.stop(); } },
  methods: {
    start() {
      this.stop();
      const pages = getCurrentPages();
      this.setData({ active: pages[pages.length - 1]?.route.split("/")[1], unread: 0 });
      this.refreshBadge();
      timers.set(this, setInterval(() => this.refreshBadge(), 20000));
    },
    stop() {
      const timer = timers.get(this);
      if (timer != null) clearInterval(timer);
      timers.delete(this);
      requests.delete(this);
    },
    async refreshBadge() {
      const request = {};
      requests.set(this, request);
      if (!account()) { this.setData({ unread: 0 }); return; }
      try {
        const groups = await api<Record<string, number>>("/notifications/unread");
        if (requests.get(this) === request)
          this.setData({ unread: Object.values(groups).reduce((a, b) => a + b, 0) });
      } catch { /* The next foreground refresh retries. */ }
    },
    async selectTab(e: Tap) {
      const route = e.currentTarget.dataset.route;
      if (route !== "publish") { wx.switchTab({ url: "/pages/" + route + "/index" }); return; }
      if (!loginRequired()) return;
      try {
        const result = await wx.showActionSheet({ itemList: ["发布宠物日常", "发布领养"] });
        go("compose", { kind: result.tapIndex === 0 ? "share" : "adoption" });
      } catch { /* Sheet dismissed. */ }
    },
  },
});
