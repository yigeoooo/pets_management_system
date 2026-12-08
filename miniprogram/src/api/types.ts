import { absolute, states } from "./client";
export interface Post {
  id: number;
  author_id: number;
  author_name: string;
  author_avatar_url: string;
  title: string;
  body: string;
  kind: string;
  moderation_state?: string;
  reason?: string;
  closed?: boolean;
  published_no?: number;
  images: string[];
  media_ids: string[];
  liked: boolean;
  like_count: number;
  comment_count: number;
  adoption_status: string;
  adoption_city: string;
  adoption_requirements: string;
  version: number;
  created_at: string;
  status_updated_at: string;
  pet?: { name: string };
}
export const reviewLabels: Record<string, string> = {
  pending: "审核中",
  waiting: "图片审核中",
  review: "待人工复核",
  rejected: "审核退回",
  passed: "已通过",
};
export function formatPost(p: Post) {
  return {
    ...p,
    photos: p.images.map(absolute),
    reviewLabel: p.closed
      ? "已下架"
      : reviewLabels[p.moderation_state || ""] || "",
    avatar: absolute(p.author_avatar_url),
    label: states[p.adoption_status],
    day: p.created_at.slice(0, 10),
    changed: p.status_updated_at?.slice(0, 10),
  };
}
export interface Comment {
  id: number;
  author_id: number;
  author_name: string;
  parent_id: number | null;
  deleted_at: string | null;
  body: string;
  images: string[];
}
export interface Profile {
  user_id: number;
  nickname: string;
  city: string;
  bio: string;
  avatar_id: string | null;
  avatar_url: string;
  accepts_strangers: boolean;
  blocked_by_me: boolean;
  friend_status: string;
  requester_id: number;
  can_moderate: boolean;
  ban_reason?: string;
}
export interface Pet {
  id: number;
  name: string;
  species: string;
  species_code: string;
  sex: string;
  description: string;
  birth_date: string;
  breed: string;
  media_ids: string[];
  images: string[];
}
export interface FriendRequest {
  user_low: number;
  user_high: number;
  requester_id: number;
  nickname: string;
}
export interface Conversation {
  id: number;
  peer_id: number;
  peer_name: string;
  unread_count: number;
  last_message: string;
  status: string;
  initiator_id: number;
}
export interface Message {
  id: number;
  sender_id: number;
  body: string;
  images: string[];
  post_id: number | null;
  post_title: string | null;
}
