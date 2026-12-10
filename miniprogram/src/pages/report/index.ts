import { api, choosePhotos, Tap, Input, warn } from "../../api/client";
import { showFeedback } from "../../api/feedback";
interface Evidence { id: string; url: string }
const reasons = ["骚扰或辱骂", "欺诈或虚假信息", "色情低俗", "暴力或危险行为", "侵权或盗用", "垃圾广告", "其他"];
Page({
  data: { id: 0, name: "用户", reasons, selected: [] as string[], content: "", photos: [] as Evidence[], uploading: false, saving: false },
  onLoad(query) { this.setData({ id: Number(query.id), name: query.name || "用户" }); },
  reasonChange(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) { this.setData({ selected: e.detail.value }); },
  contentChange(e: Input) { this.setData({ content: e.detail.value }); },
  async addEvidence() {
    if (this.data.uploading || this.data.photos.length >= 4) return;
    this.setData({ uploading: true });
    try {
      const photos = await choosePhotos(4 - this.data.photos.length);
      this.setData({ photos: this.data.photos.concat(photos) });
    } catch (e) { warn(e); }
    finally { this.setData({ uploading: false }); }
  },
  removePhoto(e: Tap) { this.setData({ photos: this.data.photos.filter((_, i) => i !== Number(e.currentTarget.dataset.index)) }); },
  async submit() {
    if (this.data.saving || this.data.uploading) return;
    if (!this.data.selected.length) { warn(Error("请选择举报原因")); return; }
    this.setData({ saving: true });
    try {
      await api("/reports", "POST", { kind: "user", target_id: this.data.id, reason_codes: this.data.selected, reason: this.data.content, media_ids: this.data.photos.map(photo => photo.id) });
      showFeedback(this, "举报已提交，管理员会尽快处理");
      wx.navigateBack();
    } catch (e) { warn(e); }
    finally { this.setData({ saving: false }); }
  },
});
