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
import { Pet, Post, Profile } from "../../api/types";
import { addressCity, addressRegion, coordinateRegion, displayRegion, regionCity, regionLabel } from "../../api/location";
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
    loading: true, failed: false, id: 0,
    kind: "share",
    title: "",
    body: "",
    location: "",
    locationCity: "",
    locationRegion: "",
    friends: [] as Profile[], mentions: [] as Profile[], mentionCursor: 0, mentionSheet: false,
    city: "",
    requirements: "",
    pets: [] as Pet[],
    petIndex: 0,
    photos: [] as DraftPhoto[],
    busy: false,
  },
  async onLoad(q) {
    this.setData({
      loading: true, failed: false,
      kind: q.kind === "adoption" ? "adoption" : "share",
      id: Number(q.id || 0),
    });
    const owner = account();
    if (owner && !this.data.id) {
      this.draftKey = ["post-draft", env.origin, owner.user_id, this.data.kind].join(":");
      const saved = wx.getStorageSync(this.draftKey);
      if (saved) {
        this.petId = saved.petId || 0;
        this.setData({ mentions: saved.mentions || [], location: saved.location || "", locationCity: saved.locationCity || "", locationRegion: saved.locationRegion || "", title: saved.title, body: saved.body, city: saved.city, requirements: saved.requirements,
          photos: saved.photos.map((p: DraftPhoto) => ({ ...p, state: p.id ? "ready" : "failed" })) });
      }
    }
    try {
      const { items } = await api<Items<Pet>>("/pets");
      this.setData({ pets: items, petIndex: items.findIndex(p => p.id === this.petId) + 1 });
      if (this.data.id) {
        const p = await api<Post>("/me/posts/" + this.data.id);
        const friends = p.mention_ids?.length ? (await api<Items<Profile>>("/friendships")).items : [];
        this.setData({
          mentions: friends.filter(f => p.mention_ids?.includes(f.user_id)),
          location: p.location_name || "",
          locationCity: p.location_city || "",
          locationRegion: displayRegion(p.location_city || ""),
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
      this.setData({ failed: true });
      warn(e);
    } finally {
      this.setData({ loading: false });
    }
  },
  retryLoad() { return this.onLoad({ kind: this.data.kind, id: String(this.data.id) }); },
  onHide() { this.saveDraft(); },
  onUnload() { this.saveDraft(); },
  saveDraft() {
    if (!this.draftKey) return;
    const { title, body, city, requirements, location, locationCity, locationRegion, photos, pets, petIndex } = this.data;
    if (title || body || location || city || requirements || photos.length || petIndex) {
      wx.setStorageSync(this.draftKey, { title, body, city, requirements, location, locationCity, locationRegion, mentions: this.data.mentions, photos, petId: pets[petIndex - 1]?.id || this.petId });
    } else wx.removeStorageSync(this.draftKey);
  },
  field(e: Input) {
    const key = e.currentTarget.dataset.key;
    const value = e.detail.value;
    this.setData({ [key]: value });
    if (key === "body") {
      const cursor = e.detail.cursor ?? value.length;
      this.setData({ mentions: this.data.mentions.filter(f => value.includes("@"+f.nickname)), mentionCursor: cursor });
      if (value[cursor - 1] === "@") this.chooseMention();
    }
  },
  async chooseMention() {
    try {
      const {items} = await api<Items<Profile>>("/friendships");
      if (this.data.body[this.data.mentionCursor - 1] === "@")
        this.setData({ friends: items, mentionSheet: true });
    } catch (e) { warn(e); }
  },
  closeMention() { this.setData({ mentionSheet: false }); },
  selectMention(e: Tap) {
    const {friends, mentions, mentionCursor, body} = this.data;
    const friend = friends.find(f => f.user_id === Number(e.currentTarget.dataset.id));
    if (friend && body[mentionCursor - 1] === "@")
      this.setData({ body: body.slice(0,mentionCursor) + friend.nickname + " " + body.slice(mentionCursor),
        mentions: mentions.filter(f => f.user_id !== friend.user_id).concat(friend) });
    this.closeMention();
  },
  pet(e: WechatMiniprogram.PickerChange) {
    this.setData({ petIndex: Number(e.detail.value) + 1 });
  },
  placeRequest: 0,
  async chooseLocation() {
    const request = ++this.placeRequest;
    try {
      const place = await wx.chooseLocation({});
      if (request !== this.placeRequest) return;
      const locationCity = addressCity(place.address || "");
      const locationRegion = addressRegion(place.address || "");
      this.setData({ location: place.name || place.address, locationCity: locationRegion || locationCity, locationRegion });
      if (!locationRegion && Number.isFinite(place.latitude) && Number.isFinite(place.longitude)) {
        const resolved = await coordinateRegion(place.latitude, place.longitude).catch(() => "");
        if (request === this.placeRequest && resolved) this.setData({ locationCity: resolved, locationRegion: resolved });
      }
    } catch (error) {
      if (!String((error as { errMsg?: string }).errMsg).includes("cancel"))
        warn(Error("无法打开地图，请检查微信定位授权"));
    }
  },
  selectCity(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) {
    ++this.placeRequest;
    const locationRegion = regionLabel(e.detail.value);
    this.setData({ locationCity: locationRegion || regionCity(e.detail.value), locationRegion });
  },
  selectAdoptionCity(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) {
    this.setData({ city: regionLabel(e.detail.value) });
  },
  clearLocation() { ++this.placeRequest; this.setData({ location: "", locationCity: "", locationRegion: "" }); },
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
        location_name: this.data.location,
        location_city: this.data.locationCity,
        mention_ids: this.data.mentions.map(f => f.user_id),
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
