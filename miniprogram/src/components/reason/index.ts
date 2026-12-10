const prompts = new WeakMap<object, (value: string) => void>();
Component({
  data: { visible: false, title: "", reason: "", error: "" },
  lifetimes: { detached() { this.finish(""); } },
  methods: {
    ask(title: string): Promise<string> {
      this.finish("");
      this.setData({ visible: true, title, reason: "", error: "" });
      return new Promise(resolve => { prompts.set(this, resolve); });
    },
    edit(e: WechatMiniprogram.Input) { this.setData({ reason: e.detail.value, error: "" }); },
    confirm() {
      const reason = this.data.reason.trim();
      if (!reason) { this.setData({ error: "请填写原因" }); return; }
      this.finish(reason);
    },
    cancel() { this.finish(""); },
    finish(value: string) {
      prompts.get(this)?.(value);
      prompts.delete(this);
      if (this.data.visible) this.setData({ visible: false });
    },
  },
});
