import {
  api,
  account,
  absolute,
  confirm,
  go,
  Tap,
  warn,
} from "../../api/client";
import { Profile } from "../../api/types";
Page({
  data: { id: 0, p: null as Profile | null, me: 0, avatar: "" },
  onLoad(q) {
    this.setData({ id: Number(q.id), me: account()?.user_id || 0 });
  },
  async onShow() {
    try {
      const p = await api<Profile>("/users/" + this.data.id);
      this.setData({ p, avatar: absolute(p.avatar_url) });
    } catch (e) {
      warn(e);
    }
  },
  chat() {
    go("chat", { peer: this.data.id });
  },
  async act(e: Tap) {
    const { id } = this.data;
    const op = e.currentTarget.dataset.op;
    try {
      if (op === "friend")
        await api("/users/" + id + "/friend-request", "POST");
      else if (op === "remove") {
        if (!(await confirm("解除好友关系？"))) return;
        await api("/friendships/" + id, "DELETE");
      } else if (op === "block") {
        if (!(await confirm("屏蔽后将停止好友申请和私信。"))) return;
        await api("/users/" + id + "/block", "POST");
      } else await api("/users/" + id + "/block", "DELETE");
      await this.onShow();
    } catch (e) {
      warn(e);
    }
  },
});
