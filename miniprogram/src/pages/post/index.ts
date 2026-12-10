import { showFeedback } from "../../api/feedback";
import {
  account,
  api,
  nonce,
  absolute,
  choosePhotos,
  confirm,
  go,
  loginRequired,
  Input,
  Items,
  Photo,
  Tap,
  warn,
  errorText,
} from "../../api/client";
import { Post, Comment, formatPost, Profile } from "../../api/types";
const commentSortOptions = [
  { value: "likes", label: "最多赞" },
  { value: "replies", label: "回复最多" },
  { value: "latest", label: "最新" },
];

function formatComment(c: Comment, me: number, canWrite: boolean, admin: boolean, owner: boolean) {
  const actions = [];
  if (!admin && !c.deleted_at) {
    actions.push({ key: "like", icon: c.liked ? "heart-filled" : "heart", content: String(c.like_count || "赞") });
    if (owner) actions.push({ key: "pin", content: c.pinned ? "取消置顶" : "置顶" });
  }
  if (canWrite && !c.deleted_at) actions.push({ key: "reply", content: "回复", icon: "chat" });
  if (!admin && !c.deleted_at && c.author_id === me)
    actions.push({ key: "edit", content: "修改" }, { key: "delete", content: "删除", placement: "end" });

  return { ...c, actions, avatar: absolute(c.author_avatar_url || c.avatar_url || ""), day: c.created_at.slice(0, 16).replace("T", " "),
    images: c.images.map(absolute), target: c.parent_id && c.parent_id !== c.thread_id ? c.reply_to_name || "" : "" };
}
type CommentRow = ReturnType<typeof formatComment>;
type Thread = { id: number; root?: CommentRow; replies: CommentRow[]; expanded: boolean };

function threadsFor(rows: CommentRow[], expanded: number[], partial: number[] = []) {
  const groups = new Map<number, Thread>();
  for (const row of rows) {
    const id = row.thread_id;
    const group: Thread = groups.get(id) || { id, replies: [], expanded: expanded.includes(id) };
    if (row.id === id) group.root = row;
    else group.replies.push(row);
    groups.set(id, group);
  }
  return [...groups.values()].map(thread => {
    const total = thread.replies.length;
    const state = thread.expanded ? "expanded" : partial.includes(thread.id) ? "partial" : "collapsed";
    const count = !thread.root || state === "expanded" ? total : state === "partial" ? 3 : 1;
    return { ...thread, visibleReplies: thread.replies.slice(0, count),
      folds: { total, state, step: total > 4 ? 3 : 2,
        content: { collapsed: "展开剩余 " + (total - 1) + " 条回复",
          partial: ["再看 " + (total - 3) + " 条回复", "收起"], expanded: "收起回复" } },
    };
  });
}
Page({
  visible: false,
  commentsRetryAppend: false,
  timer: undefined as ReturnType<typeof setTimeout> | undefined,
  rows: [] as CommentRow[],
  expanded: [] as number[],
  partial: [] as number[],
  commentRequest: 0,
  commentCursor: "",
  changingComment: false,
  data: {
    id: 0,
    me: 0,
    mine: false, admin: false,
    p: null as ReturnType<typeof formatPost> | null,
    friends: [] as Profile[], shareVisible: false, mentionVisible: false,
    mentionStart: 0, sendingShare: false, mentions: [] as Profile[],
    threads: [] as ReturnType<typeof threadsFor>,
    loading: true, commentsLoading: false, commentsError: false, replyName: "", focused: false, keyboardHeight: 0, uploading: false,
    more: false,
    commentSort: "likes", commentSortLabel: "最多赞", commentSortOptions,
    text: "",
    reply: 0,
    photos: [] as Photo[],
    error: "",
    busy: false,
    commentEditId: 0, commentEditBody: "",
  },
  onLoad(q) {
    this.setData({
      id: Number(q.id),
      mine: q.mine === "1", admin: q.admin === "1",
      me: account()?.user_id || 0,
    });
    this.pendingComment = Number(q.comment || 0);
  },
  pendingComment: 0,
  forwardKey: "",
  forwardPeer: 0,
  onShow() {
    this.visible = true;
    return this.refresh();
  },
  onHide() {
    this.visible = false;
    clearTimeout(this.timer);
  },
  onUnload() { this.onHide(); },
  async refresh() {
    clearTimeout(this.timer);
    if (!this.data.p) this.setData({ loading: true, error: "" });
    try {
      const p = await api<Post>(
        (this.data.admin ? "/moderation/posts/" : this.data.mine ? "/me/posts/" : "/posts/") + this.data.id,
      );
      this.setData({ p: formatPost(p), error: "" });
      if (!this.data.admin) this.getOpenerEventChannel?.()?.emit?.("changed", p);
      if (this.visible && ["waiting", "pending"].includes(p.moderation_state || ""))
        this.timer = setTimeout(() => this.refresh(), 15000);
      if (this.data.admin || (!p.closed && p.published_no !== 0)) await this.comments(false);
      else { this.rows = []; this.setData({ threads: [], more: false }); }
    } catch (e) {
      this.setData({ error: errorText(e), p: null });
    } finally {
      this.setData({ loading: false });
    }
  },
  async comments(append: boolean) {
    if (append && this.data.commentsLoading) return;
    this.commentsRetryAppend = append;
    const seq = this.commentRequest = (this.commentRequest || 0) + 1;
    const prev: CommentRow[] = append ? this.rows || [] : [];
    const query = "?sort=" + this.data.commentSort + (append ? "&after=" + encodeURIComponent(this.commentCursor) : "");
    this.setData({ commentsLoading: true, commentsError: false });
    try {
      const r = await api<Items<Comment> & { next_cursor: string | null }>((this.data.admin ? "/moderation/posts/" : "/posts/") + this.data.id + "/comment-threads" + query);
      if (seq !== this.commentRequest) return;
      const { p, me, admin } = this.data;
      const canWrite = !!p && !admin && !p.closed && p.published_no !== 0 && (!p.adoption_status || p.adoption_status === "open");
      this.commentCursor = r.next_cursor || "";
      const seen = new Set(prev.map(row => row.id));
      this.rows = prev.concat(r.items.filter(c => !seen.has(c.id)).map(c => formatComment(c, me, canWrite, admin, p?.author_id === me)));
      this.setData({ threads: threadsFor(this.rows, this.expanded || [], this.partial), more: !!this.commentCursor });
      if (this.pendingComment) {
        const id = this.pendingComment;
        const thread = this.data.threads.find(item => item.id === id || item.replies.some(reply => reply.id === id));
        if (thread) {
          this.pendingComment = 0;
          this.expanded = [...(this.expanded || []), thread.id];
          this.setData({ threads: threadsFor(this.rows, this.expanded, this.partial) },
            () => wx.pageScrollTo({ selector: "#comment-" + id, duration: 250 }));
        } else if (this.data.more) {
          this.setData({ commentsLoading: false });
          await this.comments(true);
        } else {
          this.pendingComment = 0;
          wx.showToast({ title: "这条评论已不可查看", icon: "none" });
        }
      }
    } catch (e) {
      if (seq === this.commentRequest) this.setData({ commentsError: true });
    } finally {
      if (seq === this.commentRequest) this.setData({ commentsLoading: false });
    }
  },
  sortComments(e: WechatMiniprogram.CustomEvent<{ value: string }>) {
    const option = commentSortOptions.find(item => item.value === e.detail.value);
    if (!option || option.value === this.data.commentSort) return;
    this.expanded = [];
    this.partial = [];
    this.rows = [];
    this.commentCursor = "";
    this.setData({ commentSort: option.value, commentSortLabel: option.label, threads: [], more: false });
    return this.comments(false);
  },
  older() { return this.comments(this.data.commentsError ? this.commentsRetryAppend : !!this.rows.length); },
  foldThread(e: WechatMiniprogram.CustomEvent<{ fold: { state: string } }>) {
    const id = Number(e.currentTarget.dataset.id);
    const state = e.detail.fold.state;
    this.expanded = (this.expanded || []).filter((key: number) => key !== id);
    this.partial = (this.partial || []).filter((key: number) => key !== id);
    if (state === "expanded") this.expanded.push(id);
    if (state === "partial") this.partial.push(id);
    this.setData({ threads: threadsFor(this.rows, this.expanded, this.partial) });
  },
  async commentAction(e: WechatMiniprogram.CustomEvent<{ action: { key: string } }>) {
    if (e.detail.action.key === "reply") return this.startReply(e);
    if (e.detail.action.key === "edit") return this.startEditComment(e);
    if (e.detail.action.key === "delete") return this.delComment(e);
    const action = e.detail.action.key;
    if ((action !== "like" && action !== "pin") || this.changingComment || !loginRequired()) return;
    const row = this.rows.find((c: CommentRow) => c.id === Number(e.currentTarget.dataset.id));
    if (!row) return;
    this.changingComment = true;
    try {
      const remove = action === "like" ? row.liked : row.pinned;
      await api("/posts/" + this.data.id + "/comments/" + row.id + "/" + action, remove ? "DELETE" : "PUT");
      if (action === "pin") showFeedback(this, remove ? "已取消置顶" : "评论已置顶");
      await this.comments(false);
    } catch (e) { warn(e); }
    finally { this.changingComment = false; }
  },
  startEditComment(e: WechatMiniprogram.BaseEvent) {
    const id = Number(e.currentTarget.dataset.id);
    const row = this.rows.find((item: CommentRow) => item.id === id);
    if (row) this.setData({ commentEditId: id, commentEditBody: row.body });
  },
  editCommentInput(e: Input) { this.setData({ commentEditBody: e.detail.value }); },
  closeCommentEdit() { this.setData({ commentEditId: 0, commentEditBody: "" }); },
  async saveComment() {
    const { commentEditId, commentEditBody } = this.data;
    if (!commentEditId || this.changingComment) return;
    this.changingComment = true;
    try {
      await api("/posts/" + this.data.id + "/comments/" + commentEditId, "PUT", { body: commentEditBody });
      this.setData({ commentEditId: 0, commentEditBody: "" });
      showFeedback(this, "评论已修改");
      await this.refresh();
    } catch (e) { warn(e); }
    finally { this.changingComment = false; }
  },
  keyboard(e: WechatMiniprogram.InputKeyboardHeightChange) {
    this.setData({ keyboardHeight: e.detail.height });
  },
  blur() { this.setData({ focused: false }); },
  cancelReply() { this.setData({ reply: 0, replyName: "" }); },
  async like() {
    if (!loginRequired()) return;
    const p = this.data.p;
    if (!p) return;
    try {
      await api("/posts/" + p.id + "/like", p.liked ? "DELETE" : "PUT");
      await this.refresh();
    } catch (e) {
      warn(e);
    }
  },
  async status(e: Tap) {
    const p = this.data.p;
    if (!p) return;
    try {
      if (!(await confirm("确认修改这条领养帖的状态？"))) return;
      await api("/adoptions/" + p.id + "/status", "PUT", {
        status: e.currentTarget.dataset.status,
        version: p.version,
      });
      showFeedback(this, "领养状态已更新");
    } catch (e) {
      warn(e);
    }
    await this.refresh();
  },
  author() {
    const p = this.data.p;
    if (p) go(this.data.admin ? "review-user" : "person", { id: p.author_id });
  },
  async approveSubmission() {
    const p = this.data.p;
    if (!this.data.admin || !p?.decision_version || this.data.busy) return;
    this.setData({ busy: true });
    try {
      const reason = await this.selectComponent("#reason").ask("人工通过此版投稿");
      if (!reason) return;
      await api("/moderation/posts/" + p.id, "PUT", { decision: "approve", version: p.decision_version, reason });
      showFeedback(this, "已人工通过");
    } catch (e) { warn(e); }
    finally { this.setData({ busy: false }); await this.refresh(); }
  },
  async togglePostPin() {
    const p = this.data.p;
    if (!p?.can_manage_pin || this.data.busy) return;
    this.setData({ busy: true });
    try {
      await api("/moderation/posts/" + p.id + "/pin", p.pin_order ? "DELETE" : "PUT");
      showFeedback(this, p.pin_order ? "已取消置顶" : "已在本板块置顶");
      await this.refresh();
    } catch (e) { warn(e); }
    finally { this.setData({ busy: false }); }
  },
  commentAuthor(e: Tap) {
    const id = e.currentTarget.dataset.id;
    if (id) go("person", { id });
  },
  chat() {
    if (!loginRequired()) return;
    const p = this.data.p;
    if (p) go("chat", { peer: p.author_id, post: p.id });
  },
  edit() {
    go("compose", { id: this.data.id });
  },
  async remove() {
    try {
      if (await confirm("删除后将无法重新开放这条帖子。")) {
        await api("/posts/" + this.data.id, "DELETE");
        this.getOpenerEventChannel?.()?.emit?.("removed");
        const pages = getCurrentPages();
        const previous = pages[pages.length - 2];
        wx.navigateBack({ success: () => { if (previous) showFeedback(previous, "帖子已删除"); } });
      }
    } catch (e) {
      warn(e);
    }
  },
  async toggleVisibility() {
    const p = this.data.p;
    if (!p || p.author_id !== this.data.me) return;
    const hidden = !p.author_hidden;
    if (!(await confirm(hidden ? "隐藏后，其他人无法在社区、主页或通过旧链接查看这条帖子。" : "取消单帖隐藏？展示仍受「我的发布」权限和帖子审核状态控制。"))) return;
    try {
      await api("/me/posts/" + p.id + "/visibility", "PUT", { hidden });
      await this.refresh();
      if (hidden) this.getOpenerEventChannel?.()?.emit?.("hidden");
      showFeedback(this, hidden ? "帖子已隐藏" : "已取消单帖隐藏");
    } catch (e) { warn(e); }
  },
  write(e: Input) {
    const value = e.detail.value;
    const cursor = e.detail.cursor ?? value.length;
    this.setData({ text: value, mentionStart: cursor, mentions: this.data.mentions.filter(f => value.includes("@"+f.nickname+" ")) });
    if (value.slice(cursor - 1, cursor) === "@" && loginRequired()) this.loadFriends("mention");
  },
  async loadFriends(mode: "mention" | "share") {
    try {
      const result = await api<Items<Profile>>("/friendships");
      this.setData({ friends: result.items, mentionVisible: mode === "mention", shareVisible: mode === "share" });
      if (!result.items.length) wx.showToast({ title: "先添加好友", icon: "none" });
    } catch (e) { warn(e); }
  },
  closeFriends() { this.setData({ mentionVisible: false, shareVisible: false }); },
  selectMention(e: Tap) {
    const id = Number(e.currentTarget.dataset.id);
    const friend = this.data.friends.find(item => item.user_id === id);
    if (!friend) return;
    const start = this.data.mentionStart - 1;
    if (this.data.text[start] !== "@") return this.closeFriends();
    const text = this.data.text.slice(0, start) + "@" + friend.nickname + " " + this.data.text.slice(this.data.mentionStart);
    this.setData({ text, mentions: this.data.mentions.filter(f => f.user_id !== id).concat(friend), mentionVisible: false, focused: true });
  },
  share() {
    if (!loginRequired()) return;
    if (!this.data.p || this.data.p.published_no === 0) return;
    return this.loadFriends("share");
  },
  async forward(e: Tap) {
    const peer = Number(e.currentTarget.dataset.id);
    const p = this.data.p;
    if (!p || !peer || this.data.sendingShare) return;
    if (this.forwardPeer !== peer || !this.forwardKey) this.forwardKey = nonce();
    this.forwardPeer = peer;
    this.setData({ sendingShare: true });
    try {
      const receipt = await api<{ conversation_id: number }>("/users/" + peer + "/messages", "POST", {
        body: "", post_id: p.id, media_ids: [], mention_ids: [],
        client_id: this.forwardKey, forward: true,
      });
      this.forwardKey = "";
      this.setData({ shareVisible: false });
      go("chat", { id: receipt.conversation_id, peer });
    } catch (e) { warn(e); } finally { this.setData({ sendingShare: false }); }
  },
  startReply(e: WechatMiniprogram.BaseEvent) {
    if (!loginRequired()) return;
    this.setData({ reply: Number(e.currentTarget.dataset.id), replyName: e.currentTarget.dataset.name || "", focused: true });
  },
  async add() {
    if (!loginRequired() || this.data.uploading || this.data.busy) return;
    this.setData({ uploading: true });
    try {
      this.setData({
        photos: this.data.photos.concat(
          await choosePhotos(4 - this.data.photos.length),
        ),
      });
    } catch (e) {
      warn(e);
    }
    this.setData({ uploading: false });
  },
  async send() {
    if (!loginRequired()) return;
    if (this.data.busy || this.data.uploading || (!this.data.text.trim() && !this.data.photos.length)) return;
    this.setData({ busy: true });
    try {
      await api("/posts/" + this.data.id + "/comments", "POST", {
        body: this.data.text,
        mention_ids: this.data.mentions.map(f => f.user_id),
        parent_id: this.data.reply || null,
        media_ids: this.data.photos.map((p) => p.id),
      });
      const thread = this.data.threads.find(t => t.id === this.data.reply || t.replies.some(r => r.id === this.data.reply));
      this.expanded ||= [];
      if (thread && !this.expanded.includes(thread.id)) this.expanded.push(thread.id);
      this.setData({ text: "", mentions: [], reply: 0, replyName: "", photos: [], focused: false });
      await this.refresh();
    } catch (e) {
      warn(e);
    } finally {
      this.setData({ busy: false });
    }
  },
  async delComment(e: WechatMiniprogram.BaseEvent) {
    try {
      if (await confirm("删除这条评论？")) {
        await api(
          "/posts/" + this.data.id + "/comments/" + e.currentTarget.dataset.id,
          "DELETE",
        );
        showFeedback(this, "评论已删除");
        await this.refresh();
      }
    } catch (e) {
      warn(e);
    }
  },
  previewSlide(e: WechatMiniprogram.CustomEvent<{ index: number }>) {
    const photos = this.data.p?.photos;
    if (photos?.length) wx.previewImage({ urls: photos, current: photos[e.detail.index] });
  },
  preview(e: Tap) {
    wx.previewImage({
      urls: e.currentTarget.dataset.urls,
      current: e.currentTarget.dataset.src,
    });
  },
  async report() {
    if (!loginRequired()) return;
    try {
      const reason = await this.selectComponent("#reason").ask("举报帖子");
      if (reason) {
        await api("/reports", "POST", {
          kind: "post",
          target_id: this.data.id,
          reason,
        });
        showFeedback(this, "举报已提交");
      }
    } catch (e) {
      warn(e);
    }
  },
});
