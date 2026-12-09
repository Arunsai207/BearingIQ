CREATE DATABASE IF NOT EXISTS bearingiq_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'bearingiq_user'@'localhost' IDENTIFIED BY 'CHANGE_THIS_PASSWORD';
GRANT ALL PRIVILEGES ON bearingiq_db.* TO 'bearingiq_user'@'localhost';
FLUSH PRIVILEGES;
-- SQLAlchemy creates users, datasets and analyses tables on first API startup.
