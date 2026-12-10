import { absolute, states } from "./client";
export interface Post {
  pin_order?: number | null;
  can_manage_pin?: boolean;
  author_hidden?: boolean;
  posts_public?: boolean;
  deleted?: boolean;
  id: number;
  author_id: number;
  author_name: string;
  author_avatar_url: string;
  title: string;
  body: string;
  kind: string;
  location_name?: string;
  location_city?: string;
  mention_ids?: number[];
  moderation_state?: string;
  avatar_url?: string;
  reason?: string;
  closed?: boolean;
  published_no?: number;
  decision_version?: number;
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
  waiting: "审核中",
  review: "待人工审核",
  rejected: "审核退回",
  passed: "已发布",
};
export function formatPost(p: Post) {
  return {
    ...p,
    photos: p.images.map(absolute),
    thumbnails: p.images.map(url => absolute(url) + (url.includes("?") ? "&" : "?") + "size=card"),
    reviewLabel: p.closed
      ? "已下架"
      : reviewLabels[p.moderation_state || ""] || "",
    avatar: absolute(p.author_avatar_url || p.avatar_url || ""),
    label: states[p.adoption_status],
    day: p.created_at.slice(0, 10),
    changed: p.status_updated_at?.slice(0, 10),
  };
}
export interface Comment {
  id: number;
  author_id: number;
  author_name: string;
  author_city?: string;
  thread_id: number;
  reply_to_name?: string;
  like_count: number;
  liked: boolean;
  pinned: boolean;
  author_avatar_url: string;
  created_at: string;
  avatar_url?: string;
  parent_id: number | null;
  deleted_at: string | null;
  body: string;
  images: string[];
}
export interface Profile {
  following: boolean;
  following_count: number;
  follower_count: number;
  received_comments: number;
  received_likes: number;
  account_number: string;
  reminder_templates?: Record<string, string>;
  user_id: number;
  nickname: string;
  city: string;
  bio: string;
  avatar_id: string | null;
  avatar_url: string;
  cover_id: string | null;
  cover_url: string;
  accepts_strangers: boolean;
  blocked_by_me: boolean;
  friend_status: string;
  requester_id: number;
  can_moderate: boolean;
  ban_reason?: string;
  posts_public: boolean;
  pets_public: boolean;
  history_public: boolean;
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
type ProfilePet = Pick<Pet, "id" | "name" | "species" | "breed" | "sex" | "birth_date" | "description" | "images">;
export interface ProfileWithPets extends Profile {
  pets: ProfilePet[];
  posts?: Post[];
}
export interface Visit { id: number; title: string; viewed_at: string; unavailable: boolean }
export const profileSections = [
  { key: "posts", label: "我的发布", setting: "posts_public" as const },
  { key: "pets", label: "我的宠物", setting: "pets_public" as const },
  { key: "history", label: "浏览记录", setting: "history_public" as const },
];
export function formatProfilePet(pet: ProfilePet) {
  const images = pet.images.map(absolute);
  return {
    ...pet,
    images,
    thumbnails: images.map(url => url + "?size=card"),
  };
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
  peer_avatar_url?: string;
  last_message_at?: string;
  unread_count: number;
  last_message: string;
  status: string;
  initiator_id: number;
}
export interface Message {
  id: number;
  avatar_url?: string;
  sender_id: number;
  body: string;
  images: string[];
  post_id: number | null;
  post_title: string | null;
}
