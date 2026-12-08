import {
  api,
  choosePhotos,
  Photo,
  Input,
  Tap,
  warn,
  Items,
  go,
  absolute,
} from "../../api/client";
import { Pet, Post } from "../../api/types";
Page({
  data: {
    id: 0,
    kind: "share",
    title: "",
    body: "",
    city: "",
    requirements: "",
    pets: [] as Pet[],
    petIndex: 0,
    photos: [] as Photo[],
    busy: false,
  },
  async onLoad(q) {
    this.setData({
      kind: q.kind === "adoption" ? "adoption" : "share",
      id: Number(q.id || 0),
    });
    try {
      const { items } = await api<Items<Pet>>("/pets");
      this.setData({ pets: items });
      if (this.data.id) {
        const p = await api<Post>("/me/posts/" + this.data.id);
        this.setData({
          title: p.title,
          body: p.body,
          kind: p.kind,
          city: p.adoption_city || "",
          requirements: p.adoption_requirements || "",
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
  pet(e: WechatMiniprogram.PickerChange) {
    this.setData({ petIndex: Number(e.detail.value) + 1 });
  },
  clearPet() {
    this.setData({ petIndex: 0 });
  },
  async add() {
    try {
      const added = await choosePhotos(9 - this.data.photos.length);
      this.setData({ photos: this.data.photos.concat(added) });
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
        wx.redirectTo({ url: "/pages/post/index?id=" + p.id + "&mine=1" });
      }
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ busy: false });
    }
  },
});
