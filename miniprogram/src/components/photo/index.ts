Component({
  properties: {
    src: String,
    size: { type: String, value: "card" },
    mode: { type: String, value: "aspectFill" },
    lazy: Boolean,
  },
  data: { displaySrc: "", ready: false },
  observers: {
    "src, size"(src: string, size: string) {
      const resize = size !== "full" && /\/api\/media\/[^?]+$/.test(src);
      const displaySrc = resize ? src + "?size=" + size : src;
      if (displaySrc !== this.data.displaySrc) this.setData({ displaySrc, ready: false });
    },
  },
  methods: {
    loaded() { this.setData({ ready: true }); },
    fallback() {
      if (this.data.displaySrc !== this.data.src) this.setData({ displaySrc: this.data.src, ready: false });
    },
  },
});
