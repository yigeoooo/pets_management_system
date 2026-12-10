Component({
  properties: {
    pet: Object,
  },
  methods: {
    preview(e: WechatMiniprogram.CustomEvent<{ index?: number }>) {
      const urls: string[] = this.data.pet.images;
      const current = urls[e.detail.index ?? 0];
      if (current) wx.previewImage({ current, urls });
    },
  },
});
