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
  return new Promise((resolve, reject) =>
    wx.request({
      url: absolute("/api" + path),
      method,
      data,
      header: { Authorization: "Bearer " + (owner || "") },
      success: (r) => {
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
    }),
  );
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
export async function choosePhotos(count: number): Promise<Photo[]> {
  if (count < 1) return [];
  const { tempFiles } = await wx.chooseMedia({
    count,
    mediaType: ["image"],
    sourceType: ["album", "camera"],
  });
  return Promise.all(
    tempFiles.map(
      (file) =>
        new Promise<Photo>((resolve, reject) =>
          wx.uploadFile({
            url: absolute("/api/media"),
            filePath: file.tempFilePath,
            name: "file",
            header: { Authorization: "Bearer " + account()?.token },
            success: (r) => {
              try {
                const result = JSON.parse(r.data);
                if (r.statusCode !== 201)
                  throw Error(result.error || "上传失败");
                resolve({ id: result.id, url: absolute(result.url) });
              } catch (e) {
                reject(e);
              }
            },
            fail: () => reject(Error("图片上传失败")),
          }),
        ),
    ),
  );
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
