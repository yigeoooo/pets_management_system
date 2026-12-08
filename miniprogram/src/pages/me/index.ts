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
import { Profile, Pet } from "../../api/types";
Page({
  data: { p: null as Profile | null, pets: [] as Pet[], avatar: "" },
  async onShow() {
    if (!account()) {
      this.setData({ p: null, pets: [] });
      return;
    }
    try {
      const p = await api<Profile>("/me");
      const pets = p.ban_reason
        ? { items: [] }
        : await api<Items<Pet>>("/pets");
      this.setData({ p, avatar: absolute(p.avatar_url), pets: pets.items });
    } catch (e) {
      warn(e);
    }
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
