import {
  api,
  choosePhotoPaths,
  uploadPhoto,
  account,
  env,
  Input,
  Tap,
  warn,
  Items,
  absolute,
} from "../../api/client";
import { Pet, Post } from "../../api/types";
interface DraftPhoto {
  key: string;
  url: string;
  id: string;
  state: "uploading" | "ready" | "failed";
}
Page({
  serial: 0,
  draftKey: "",
  picking: false,
  petId: 0,
  data: {
    id: 0,
    kind: "share",
    title: "",
    body: "",
    city: "",
    requirements: "",
    pets: [] as Pet[],
    petIndex: 0,
    photos: [] as DraftPhoto[],
    busy: false,
  },
  async onLoad(q) {
    this.setData({
      kind: q.kind === "adoption" ? "adoption" : "share",
      id: Number(q.id || 0),
    });
    const owner = account();
    if (owner && !this.data.id) {
      this.draftKey = ["post-draft", env.origin, owner.user_id, this.data.kind].join(":");
      const saved = wx.getStorageSync(this.draftKey);
      if (saved) {
        this.petId = saved.petId || 0;
        this.setData({ title: saved.title, body: saved.body, city: saved.city, requirements: saved.requirements,
          photos: saved.photos.map((p: DraftPhoto) => ({ ...p, state: p.id ? "ready" : "failed" })) });
      }
    }
    try {
      const { items } = await api<Items<Pet>>("/pets");
      this.setData({ pets: items, petIndex: items.findIndex(p => p.id === this.petId) + 1 });
      if (this.data.id) {
        const p = await api<Post>("/me/posts/" + this.data.id);
        this.setData({
          title: p.title,
          body: p.body,
          kind: p.kind,
          city: p.adoption_city || "",
          requirements: p.adoption_requirements || "",
          photos: p.media_ids.map((id, i) => ({
            id, key: id, state: "ready" as const,
            url: absolute(p.images[i]),
          })),
        });
      }
    } catch (e) {
      warn(e);
    }
  },
  onHide() { this.saveDraft(); },
  onUnload() { this.saveDraft(); },
  saveDraft() {
    if (!this.draftKey) return;
    const { title, body, city, requirements, photos, pets, petIndex } = this.data;
    if (title || body || city || requirements || photos.length || petIndex) {
      wx.setStorageSync(this.draftKey, { title, body, city, requirements, photos, petId: pets[petIndex - 1]?.id || this.petId });
    } else wx.removeStorageSync(this.draftKey);
  },
  field(e: Input) {
    this.setData({ [e.currentTarget.dataset.key]: e.detail.value });
  },
  pet(e: WechatMiniprogram.PickerChange) {
    this.setData({ petIndex: Number(e.detail.value) + 1 });
  },
  clearPet() {
    this.petId = 0;
    this.setData({ petIndex: 0 });
  },
  async add() {
    if (this.picking || this.data.busy) return;
    this.picking = true;
    try {
      const paths = await choosePhotoPaths(9 - this.data.photos.length);
      const photos = paths.map(url => ({ key: Date.now() + "-" + this.serial++, id: "", url, state: "uploading" as const }));
      this.setData({ photos: this.data.photos.concat(photos) });
      const results = await Promise.all(photos.map(p => this.upload(p)));
      const error = results.find(Boolean);
      if (error) warn(error);
    } catch (e) {
      warn(e);
    } finally {
      this.picking = false;
    }
  },
  async upload(photo: DraftPhoto) {
    const update = (changes: Partial<DraftPhoto>) => this.setData({
      photos: this.data.photos.map(p => p.key === photo.key ? { ...p, ...changes } : p),
    });
    update({ state: "uploading" });
    try {
      const uploaded = await uploadPhoto(photo.url);
      update({ ...uploaded, state: "ready" });
    } catch (error) {
      update({ state: "failed" });
      return error;
    }
  },
  async retry(e: Tap) {
    const photo = this.data.photos.find(p => p.key === e.currentTarget.dataset.key);
    if (photo?.state !== "failed" || this.data.busy) return;
    const error = await this.upload(photo);
    if (error) warn(error);
  },
  preview(e: Tap) {
    wx.previewImage({ current: e.currentTarget.dataset.src, urls: this.data.photos.map(p => p.url) });
  },
  remove(e: Tap) {
    if (!this.data.busy) this.setData({ photos: this.data.photos.filter(p => p.key !== e.currentTarget.dataset.key) });
  },
  async submit() {
    if (this.data.busy) return;
    this.setData({ busy: true });
    try {
      const {
        id,
        kind,
        title,
        body,
        city,
        requirements,
        photos,
        pets,
        petIndex,
      } = this.data;
      if (!title.trim()) throw Error("请填写标题");
      if (this.picking || photos.some(p => p.state === "uploading")) throw Error("请等待图片上传完成");
      if (photos.some(p => p.state === "failed")) throw Error("请重试或移除上传失败的图片");
      const fields = {
        title,
        body,
        city,
        requirements,
        media_ids: photos.map((p) => p.id),
        pet_id: pets[petIndex - 1]?.id,
      };
      if (id) {
        await api("/posts/" + id, "PUT", fields);
        wx.navigateBack();
      } else {
        const p = await api<{ id: number }>(
          kind === "adoption" ? "/adoptions" : "/posts",
          "POST",
          fields,
        );
        if (this.draftKey) wx.removeStorageSync(this.draftKey);
        this.draftKey = "";
        wx.redirectTo({ url: "/pages/post/index?id=" + p.id + "&mine=1" });
      }
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ busy: false });
    }
  },
});
