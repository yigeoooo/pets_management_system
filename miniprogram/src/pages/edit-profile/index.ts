import { api, absolute, choosePhotos, Input, warn } from "../../api/client";
import { displayRegion, regionLabel } from "../../api/location";
import { Profile } from "../../api/types";
Page({
  data: {
    loading: true, failed: false, saving: false,
    region: [] as string[],
    nickname: "",
    city: "",
    bio: "",
    avatar_id: null as string | null,
    avatar: "",
    cover_id: null as string | null,
    cover: "",
    accepts_strangers: true,
  },
  async onLoad() {
    this.setData({ loading: true, failed: false });
    try {
      const p = await api<Profile>("/me");
      const city = displayRegion(p.city);
      this.setData({
        nickname: p.nickname,
        city,
        region: city?.includes("/") ? city.split("/") : [],
        bio: p.bio,
        avatar_id: p.avatar_id,
        avatar: absolute(p.avatar_url),
        cover_id: p.cover_id,
        cover: absolute(p.cover_url),
        accepts_strangers: p.accepts_strangers,
      });
    } catch (e) {
      this.setData({ failed: true });
      warn(e);
    } finally {
      this.setData({ loading: false });
    }
  },
  field(e: Input) {
    this.setData({ [e.currentTarget.dataset.key]: e.detail.value });
  },
  chooseCity(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) {
    const region = e.detail.value;
    const city = regionLabel(region);
    if (city) this.setData({ city, region });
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
  async coverPhoto() {
    try {
      const [photo] = await choosePhotos(1);
      if (photo) this.setData({ cover_id: photo.id, cover: photo.url });
    } catch (e) {
      warn(e);
    }
  },
  async save() {
    if (this.data.saving) return;
    this.setData({ saving: true });
    try {
      const { nickname, city, bio, avatar_id, cover_id, accepts_strangers } = this.data;
      await api("/me", "PUT", { nickname, city, bio, avatar_id, cover_id, accepts_strangers });
      wx.navigateBack();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ saving: false });
    }
  },
});
