import { api, absolute, choosePhotos, Input, warn } from "../../api/client";
import { Profile } from "../../api/types";
Page({
  data: {
    nickname: "",
    city: "",
    bio: "",
    avatar_id: null as string | null,
    avatar: "",
    accepts_strangers: true,
  },
  async onLoad() {
    try {
      const p = await api<Profile>("/me");
      this.setData({
        nickname: p.nickname,
        city: p.city,
        bio: p.bio,
        avatar_id: p.avatar_id,
        avatar: absolute(p.avatar_url),
        accepts_strangers: p.accepts_strangers,
      });
    } catch (e) {
      warn(e);
    }
  },
  field(e: Input) {
    this.setData({ [e.currentTarget.dataset.key]: e.detail.value });
  },
  toggle(e: WechatMiniprogram.SwitchChange) {
    this.setData({ accepts_strangers: e.detail.value });
  },
  async photo() {
    try {
      const [photo] = await choosePhotos(1);
      if (photo) this.setData({ avatar_id: photo.id, avatar: photo.url });
    } catch (e) {
      warn(e);
    }
  },
  async save() {
    try {
      await api("/me", "PUT", this.data);
      wx.navigateBack();
    } catch (e) {
      warn(e);
    }
  },
});
