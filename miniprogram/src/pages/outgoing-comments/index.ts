import { api, go, warn, Tap } from "../../api/client";
interface Row { id: number; post_id: number; body: string; title: string; created_at: string; unavailable: boolean }
Page({
  data: { items: [] as Row[], loading: true, failed: false },
  async onShow() {
    try {
      const result = await api<{ items: Row[] }>("/me/comments");
      this.setData({ items: result.items, failed: false });
    } catch (e) { this.setData({ failed: true }); warn(e); }
    finally { this.setData({ loading: false }); }
  },
  open(e: Tap) {
    const item = this.data.items.find(row => row.id === Number(e.currentTarget.dataset.id));
    if (!item) return;
    if (item.unavailable) { wx.showToast({ title: "帖子已隐藏、下架或删除", icon: "none" }); return; }
    go("post", { id: item.post_id, comment: item.id });
  },
});
