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
      warn(e);
    }
  },
  field(e: Input) {
    this.setData({ [e.currentTarget.dataset.key]: e.detail.value });
  },
  species(e: WechatMiniprogram.PickerChange) {
    const x = this.data.speciesOptions[Number(e.detail.value)];
    this.setData({ species_code: x.code, species: x.label });
  },
  sex(e: WechatMiniprogram.PickerChange) {
    const i = Number(e.detail.value);
    this.setData({ sexIndex: i, sex: ["unknown", "male", "female"][i] });
  },
  birth(e: WechatMiniprogram.PickerChange) {
    this.setData({ birth_date: String(e.detail.value) });
  },
  async add() {
    try {
      this.setData({
        photos: this.data.photos.concat(
          await choosePhotos(6 - this.data.photos.length),
        ),
      });
    } catch (e) {
      warn(e);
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
