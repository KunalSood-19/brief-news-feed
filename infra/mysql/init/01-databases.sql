-- Brief local development database bootstrap.
-- One database and one least-privilege application user per service.
-- These credentials are development defaults; override them for any shared or
-- production deployment (see README and .env.example).

CREATE DATABASE IF NOT EXISTS brief_auth_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_user_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_social_graph_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_post_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_feed_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_interaction_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_media_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE DATABASE IF NOT EXISTS brief_moderation_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'brief_auth'@'%' IDENTIFIED BY 'brief_auth_dev_pw';
CREATE USER IF NOT EXISTS 'brief_user'@'%' IDENTIFIED BY 'brief_user_dev_pw';
CREATE USER IF NOT EXISTS 'brief_social'@'%' IDENTIFIED BY 'brief_social_dev_pw';
CREATE USER IF NOT EXISTS 'brief_post'@'%' IDENTIFIED BY 'brief_post_dev_pw';
CREATE USER IF NOT EXISTS 'brief_feed'@'%' IDENTIFIED BY 'brief_feed_dev_pw';
CREATE USER IF NOT EXISTS 'brief_interaction'@'%' IDENTIFIED BY 'brief_interaction_dev_pw';
CREATE USER IF NOT EXISTS 'brief_media'@'%' IDENTIFIED BY 'brief_media_dev_pw';
CREATE USER IF NOT EXISTS 'brief_moderation'@'%' IDENTIFIED BY 'brief_moderation_dev_pw';

GRANT ALL PRIVILEGES ON brief_auth_db.* TO 'brief_auth'@'%';
GRANT ALL PRIVILEGES ON brief_user_db.* TO 'brief_user'@'%';
GRANT ALL PRIVILEGES ON brief_social_graph_db.* TO 'brief_social'@'%';
GRANT ALL PRIVILEGES ON brief_post_db.* TO 'brief_post'@'%';
GRANT ALL PRIVILEGES ON brief_feed_db.* TO 'brief_feed'@'%';
GRANT ALL PRIVILEGES ON brief_interaction_db.* TO 'brief_interaction'@'%';
GRANT ALL PRIVILEGES ON brief_media_db.* TO 'brief_media'@'%';
GRANT ALL PRIVILEGES ON brief_moderation_db.* TO 'brief_moderation'@'%';

FLUSH PRIVILEGES;
