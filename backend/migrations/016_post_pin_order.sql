ALTER TABLE posts ADD COLUMN pin_order integer CHECK (pin_order > 0);
COMMENT ON COLUMN posts.pin_order IS '板块内置顶编号，数字小的优先，空值表示未置顶';
CREATE INDEX posts_pins ON posts(kind, pin_order, id) WHERE pin_order IS NOT NULL;
