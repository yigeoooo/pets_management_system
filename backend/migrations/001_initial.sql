CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    openid text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash bytea PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users,
    expires_at timestamptz NOT NULL
);
CREATE INDEX sessions_expiration ON sessions (expires_at);

CREATE TABLE media (
    id uuid PRIMARY KEY,
    uploader_id bigint NOT NULL REFERENCES users,
    content_type text NOT NULL CHECK (content_type IN ('image/jpeg', 'image/png')),
    byte_size integer NOT NULL CHECK (byte_size > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
    user_id bigint PRIMARY KEY REFERENCES users,
    nickname text NOT NULL CHECK (char_length(nickname) BETWEEN 1 AND 30),
    avatar_id uuid REFERENCES media,
    bio text NOT NULL DEFAULT '',
    city text NOT NULL DEFAULT '',
    accepts_strangers boolean NOT NULL DEFAULT true
);

CREATE TABLE pet_species (
    code text PRIMARY KEY,
    label text NOT NULL UNIQUE
);

INSERT INTO pet_species (code, label) VALUES
    ('dog', '狗'), ('cat', '猫'), ('rabbit', '兔子'), ('bird', '鸟'),
    ('rodent', '啮齿类'), ('reptile', '爬宠'), ('fish', '鱼'), ('other', '其他');

CREATE TABLE pets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL,
    species_code text NOT NULL REFERENCES pet_species,
    breed text NOT NULL DEFAULT '',
    sex text NOT NULL CHECK (sex IN ('male', 'female', 'unknown')),
    birth_date date,
    description text NOT NULL DEFAULT '',
    archived_at timestamptz
);

CREATE TABLE pet_ownerships (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pet_id bigint NOT NULL REFERENCES pets,
    user_id bigint NOT NULL REFERENCES users,
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at timestamptz,
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);
CREATE UNIQUE INDEX pet_current_owner ON pet_ownerships(pet_id) WHERE ended_at IS NULL;
CREATE INDEX user_current_pets ON pet_ownerships(user_id, pet_id) WHERE ended_at IS NULL;

CREATE TABLE pet_media (
    pet_id bigint NOT NULL REFERENCES pets,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (pet_id, position),
    UNIQUE (pet_id, media_id)
);

CREATE TABLE posts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    author_id bigint NOT NULL REFERENCES users,
    kind text NOT NULL CHECK (kind IN ('share', 'adoption')),
    title text NOT NULL,
    body text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    deleted_at timestamptz
);
CREATE INDEX posts_feed ON posts(kind, id DESC) WHERE deleted_at IS NULL;
CREATE INDEX posts_author ON posts(author_id, id DESC) WHERE deleted_at IS NULL;

CREATE TABLE share_pets (
    post_id bigint PRIMARY KEY REFERENCES posts,
    pet_id bigint NOT NULL REFERENCES pets
);

CREATE TABLE post_media (
    post_id bigint NOT NULL REFERENCES posts,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (post_id, position),
    UNIQUE (post_id, media_id)
);

CREATE TABLE comments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    author_id bigint NOT NULL REFERENCES users,
    parent_id bigint,
    body text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (post_id, id),
    FOREIGN KEY (post_id, parent_id) REFERENCES comments (post_id, id)
);

CREATE TABLE comment_media (
    comment_id bigint NOT NULL REFERENCES comments,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (comment_id, position),
    UNIQUE (comment_id, media_id)
);

CREATE TABLE post_likes (
    post_id bigint NOT NULL REFERENCES posts,
    user_id bigint NOT NULL REFERENCES users,
    PRIMARY KEY (post_id, user_id)
);

CREATE TABLE adoption_listings (
    post_id bigint PRIMARY KEY REFERENCES posts,
    pet_id bigint NOT NULL REFERENCES pets,
    city text NOT NULL,
    requirements text NOT NULL,
    status text NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'completed', 'cancelled'))
);
CREATE UNIQUE INDEX one_open_listing_per_pet ON adoption_listings(pet_id)
    WHERE status IN ('open', 'in_progress');

CREATE TABLE adoption_applications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES adoption_listings,
    applicant_id bigint NOT NULL REFERENCES users,
    introduction text NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'rejected', 'withdrawn', 'completed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (post_id, applicant_id)
);
CREATE UNIQUE INDEX one_selected_application_per_listing ON adoption_applications(post_id)
    WHERE status IN ('accepted', 'completed');
CREATE INDEX applicant_history ON adoption_applications(applicant_id, id DESC);

CREATE TABLE friendships (
    user_low bigint NOT NULL REFERENCES users,
    user_high bigint NOT NULL REFERENCES users,
    requester_id bigint NOT NULL REFERENCES users,
    status text NOT NULL CHECK (status IN ('pending', 'accepted', 'declined', 'removed')),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_low, user_high),
    CHECK (user_low < user_high AND requester_id IN (user_low, user_high))
);
CREATE INDEX friendships_other_user ON friendships(user_high, user_low);

CREATE TABLE user_blocks (
    blocker_id bigint NOT NULL REFERENCES users,
    blocked_id bigint NOT NULL REFERENCES users,
    PRIMARY KEY (blocker_id, blocked_id),
    CHECK (blocker_id <> blocked_id)
);

CREATE TABLE conversations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_low bigint NOT NULL REFERENCES users,
    user_high bigint NOT NULL REFERENCES users,
    initiator_id bigint NOT NULL REFERENCES users,
    status text NOT NULL CHECK (status IN ('pending', 'accepted', 'declined')),
    UNIQUE (user_low, user_high),
    CHECK (user_low < user_high AND initiator_id IN (user_low, user_high))
);
CREATE INDEX conversations_other_user ON conversations(user_high, user_low);

CREATE TABLE messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint NOT NULL REFERENCES conversations,
    sender_id bigint NOT NULL REFERENCES users,
    client_id uuid NOT NULL,
    body text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (conversation_id, id),
    UNIQUE (conversation_id, sender_id, client_id)
);

CREATE TABLE message_media (
    message_id bigint NOT NULL REFERENCES messages,
    position smallint NOT NULL,
    media_id uuid NOT NULL REFERENCES media,
    PRIMARY KEY (message_id, position),
    UNIQUE (message_id, media_id)
);

CREATE TABLE conversation_reads (
    conversation_id bigint NOT NULL REFERENCES conversations,
    user_id bigint NOT NULL REFERENCES users,
    last_message_id bigint NOT NULL,
    PRIMARY KEY (conversation_id, user_id),
    FOREIGN KEY (conversation_id, last_message_id) REFERENCES messages (conversation_id, id)
);

CREATE TABLE notifications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recipient_id bigint NOT NULL REFERENCES users,
    actor_id bigint NOT NULL REFERENCES users,
    kind text NOT NULL CHECK (kind IN ('comment', 'friend_request', 'friend_accepted', 'adoption_request', 'adoption_update')),
    post_id bigint REFERENCES posts,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at timestamptz,
    CHECK ((post_id IS NULL) = (kind IN ('friend_request', 'friend_accepted')))
);
CREATE INDEX notification_inbox ON notifications (recipient_id, id DESC);
