import { env } from "./environment";
export { env };
export interface Account {
  token: string;
  user_id: number;
}
const key = "pet-session:" + env.origin;
export function account(): Account | undefined {
  return wx.getStorageSync(key) || undefined;
}
export function remember(value: Account) {
  wx.setStorageSync(key, value);
}
export function forget() {
  wx.removeStorageSync(key);
}
export function absolute(path: string) {
  return path ? env.origin + path : "";
}
type Method = "GET" | "POST" | "PUT" | "DELETE";
export function api<T>(
  path: string,
  method: Method = "GET",
  data?: object,
): Promise<T> {
  const owner = account()?.token;
  return new Promise((resolve, reject) => {
    const options = {
      method,
      data,
      header: { Authorization: "Bearer " + (owner || "") },
      success: (r: { statusCode: number; data: unknown }) => {
        if (account()?.token !== owner) return reject(Error("登录账号已变更"));
        if (r.statusCode >= 200 && r.statusCode < 300)
          return resolve(r.data as T);
        if (r.statusCode === 401 && owner) {
          forget();
          wx.reLaunch({ url: "/pages/feed/index" });
        }
        reject(
          Error((r.data as { error?: string })?.error || "服务暂时不可用"),
        );
      },
      fail: () => reject(Error("连接失败，请检查网络后重试")),
    };
    if (env.cloudEnv) {
      wx.cloud.callContainer({
        ...options,
        config: { env: env.cloudEnv },
        path: "/api" + path,
        header: { ...options.header, "X-WX-SERVICE": env.service, "content-type": "application/json" },
      });
    } else {
      wx.request({ ...options, url: absolute("/api" + path) });
    }
  });
}
export function errorText(e: unknown) {
  return e instanceof Error ? e.message : "操作失败，请重试";
}
export async function signIn(localName?: string) {
  const credentials =
    localName && env.local
      ? { local_name: localName }
      : { code: (await wx.login()).code };
  const result = await api<Account>("/auth/login", "POST", credentials);
  remember(result);
}
export interface Photo {
  id: string;
  url: string;
}
export async function choosePhotoPaths(count: number): Promise<string[]> {
  if (count < 1) return [];
  try {
    const { tempFiles } = await wx.chooseMedia({ count, mediaType: ["image"], sourceType: ["album", "camera"] });
    return tempFiles.map(file => file.tempFilePath);
  } catch (e) {
    if (String((e as { errMsg?: string }).errMsg).includes("cancel")) return [];
    throw e;
  }
}
export function uploadPhoto(filePath: string): Promise<Photo> {
  const token = account()?.token;
  return new Promise((resolve, reject) => wx.uploadFile({
    url: absolute("/api/media"),
    filePath,
    name: "file",
    header: { Authorization: "Bearer " + token },
    success: (r) => {
      try {
        if (account()?.token !== token) throw Error("登录账号已变更");
        const result = JSON.parse(r.data);
        if (r.statusCode !== 201 || !result.id) throw Error(result.error || "图片上传失败");
        resolve({ id: result.id, url: absolute(result.url) });
      } catch (e) {
        reject(e);
      }
    },
    fail: () => reject(Error("图片上传失败")),
  }));
}
export async function choosePhotos(count: number): Promise<Photo[]> {
  return Promise.all((await choosePhotoPaths(count)).map(uploadPhoto));
}
export function nonce() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const n = Math.floor(Math.random() * 16);
    return (c === "x" ? n : (n & 3) | 8).toString(16);
  });
}
export function go(page: string, query: Record<string, string | number> = {}) {
  const qs = Object.entries(query)
    .map(([k, v]) => k + "=" + encodeURIComponent(v))
    .join("&");
  wx.navigateTo({ url: "/pages/" + page + "/index" + (qs ? "?" + qs : "") });
}
export function confirm(content: string): Promise<boolean> {
  return wx.showModal({ title: "请确认", content }).then((r) => r.confirm);
}
export function warn(e: unknown) {
  wx.showToast({ title: errorText(e), icon: "none" });
}
export function loginRequired() {
  if (account()) return true;
  wx.showModal({
    title: "登录后继续",
    content: "登录后即可发布、点赞、评论和发送私信。",
    confirmText: "去登录",
    success: (result: { confirm: boolean }) => {
      if (result.confirm) wx.switchTab({ url: "/pages/me/index" });
    },
  });
  return false;
}
export type Tap = WechatMiniprogram.TouchEvent;
export type Input = WechatMiniprogram.Input;
export interface Items<T> {
  items: T[];
}
export function inputValue(e: Input) {
  return e.detail.value;
}
export const states: Record<string, string> = {
  open: "待领养",
  adopted: "已领养",
  withdrawn: "已撤下",
};
