import { api } from "./client";

const municipalities = /^(北京|上海|天津|重庆)市?/;

export function addressCity(address: string) {
  const text = address.trim().replace(/^中国\s*/, "");
  const municipality = text.match(/^(北京|上海|天津|重庆)市/);
  if (municipality) return municipality[1] + "市";
  const local = text.replace(/^(?:[\u4e00-\u9fff]{2,3}省|内蒙古自治区|广西壮族自治区|宁夏回族自治区|新疆维吾尔自治区|西藏自治区)\s*/, "");
  return local.match(/^([\u4e00-\u9fff]{2,12}?(?:自治州|地区|盟|市))/)?.[1] || "";
}

export function addressRegion(address: string) {
  const text = address.trim().replace(/^中国\s*/, "");
  const municipality = text.match(/^(北京市|上海市|天津市|重庆市)/);
  if (municipality) return municipality[1] + "/" + municipality[1];
  const province = text.match(/^(北京市|上海市|天津市|重庆市|[^省自治区]{2,8}(?:省|自治区))/)?.[1] || "";
  const rest = text.slice(province.length).replace(/^\s+/, "");
  const city = rest.match(/^([^区县旗]{2,12}?(?:市|自治州|地区|盟))/)?.[1] || "";
  return [province, city].filter(Boolean).join("/");
}

export function displayRegion(value: string) {
  if (!value || value.includes("/")) return value;
  const province = value.match(/^(北京市|上海市|天津市|重庆市|[^省自治区]{2,8}(?:省|自治区))/)?.[1] || "";
  if (!province || province.length === value.length) return value;
  return province + "/" + value.slice(province.length);
}

export function regionCity([province, city, district]: string[]) {
  const municipality = province?.match(municipalities);
  if (municipality) return municipality[1] + "市";
  if (city && /直辖县|直辖行政/.test(city)) return district || "";
  return city || province || "";
}

export function regionLabel([province, city, district]: string[]) {
  const municipality = province?.match(municipalities);
  if (municipality) return municipality[1] + "市/" + (city || district || municipality[1] + "市");
  if (city && /直辖县|直辖行政/.test(city)) return [province, district].filter(Boolean).join("/");
  return [province, city || district].filter(Boolean).join("/");
}

export async function coordinateCity(latitude: number, longitude: number) {
  const result = await api<{ city: string }>(`/location/city?latitude=${latitude}&longitude=${longitude}`);
  if (!result.city) throw Error("请选择城市");
  return result.city;
}

export async function coordinateRegion(latitude: number, longitude: number) {
  const result = await api<{ region: string }>(`/location/city?latitude=${latitude}&longitude=${longitude}`);
  if (!result.region) throw Error("当前位置没有可识别的省份和城市");
  return result.region;
}
