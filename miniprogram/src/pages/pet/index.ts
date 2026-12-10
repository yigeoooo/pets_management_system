import {
  api,
  absolute,
  confirm,
  choosePhotos,
  Items,
  Input,
  Photo,
  Tap,
  warn,
} from "../../api/client";
import { Pet } from "../../api/types";
Page({
  data: {
    loading: true, failed: false, saving: false, uploading: false,
    id: 0,
    name: "",
    species_code: "cat",
    species: "猫",
    speciesOptions: [] as { code: string; label: string }[],
    breed: "",
    sex: "unknown",
    sexLabels: ["未知", "公", "母"],
    sexIndex: 0,
    birth_date: "",
    description: "",
    photos: [] as Photo[],
  },
  async onLoad(q) {
    this.setData({ loading: true, failed: false });
    try {
      this.setData({
        id: Number(q.id || 0),
        speciesOptions: (
          await api<Items<{ code: string; label: string }>>("/pet-species")
        ).items,
      });
      if (this.data.id) {
        const p = (await api<Items<Pet>>("/pets")).items.find(
          (p) => p.id === this.data.id,
        );
        if (!p) throw Error("找不到宠物档案");
        this.setData({
          ...p,
          birth_date: p.birth_date || "",
          sexIndex: ["unknown", "male", "female"].indexOf(p.sex),
          photos: p.media_ids.map((id, i) => ({
            id,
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
  retry() { return this.onLoad({ id: String(this.data.id) }); },
  field(e: Input) {
    this.setData({ [e.currentTarget.dataset.key]: e.detail.value });
  },
  chooseSpecies(e: WechatMiniprogram.PickerChange) {
    const x = this.data.speciesOptions[Number(e.detail.value)];
    this.setData({ species_code: x.code, species: x.label });
  },
  chooseSex(e: WechatMiniprogram.PickerChange) {
    const i = Number(e.detail.value);
    this.setData({ sexIndex: i, sex: ["unknown", "male", "female"][i] });
  },
  birth(e: WechatMiniprogram.PickerChange) {
    this.setData({ birth_date: String(e.detail.value) });
  },
  async add() {
    if (this.data.uploading) return;
    this.setData({ uploading: true });
    try {
      this.setData({
        photos: this.data.photos.concat(
          await choosePhotos(6 - this.data.photos.length),
        ),
      });
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ uploading: false });
    }
  },
  remove(e: Tap) {
    this.setData({
      photos: this.data.photos.filter(
        (p) => p.id !== e.currentTarget.dataset.id,
      ),
    });
  },
  async save() {
    if (this.data.saving) return;
    this.setData({ saving: true });
    try {
      const d = this.data;
      await api(d.id ? "/pets/" + d.id : "/pets", d.id ? "PUT" : "POST", {
        name: d.name,
        species_code: d.species_code,
        breed: d.breed,
        birth_date: d.birth_date,
        description: d.description,
        sex: d.sex,
        media_ids: d.photos.map((p) => p.id),
      });
      wx.navigateBack();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ saving: false });
    }
  },
  async archive() {
    try {
      if (await confirm("将这只宠物归档？历史帖子将保留。")) {
        await api("/pets/" + this.data.id, "DELETE");
        wx.navigateBack();
      }
    } catch (e) {
      warn(e);
    }
  },
});
