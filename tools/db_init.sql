-- 공공자전거 재배치 점검 · 로컬 MariaDB 초기화 (사용자가 root로 1회 실행)
-- 1) 아래 두 곳의 <APP_DB_PASSWORD>를 원하는 비밀번호로 바꿔 실행합니다. (이 파일에 실제 비밀번호를 저장하지 마세요)
-- 2) 같은 비밀번호를 프로젝트 루트 .env 의 DATABASE_URL, TEST_DATABASE_URL 에만 기입합니다 (키 목록은 .env.example).
-- 실행 예: "C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p  → 접속 후 이 파일 내용을 붙여 넣기

CREATE DATABASE IF NOT EXISTS bike_reloc      CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS bike_reloc_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'bike_app'@'localhost' IDENTIFIED BY '<APP_DB_PASSWORD>';
CREATE USER IF NOT EXISTS 'bike_app'@'127.0.0.1' IDENTIFIED BY '<APP_DB_PASSWORD>';

GRANT ALL PRIVILEGES ON bike_reloc.*      TO 'bike_app'@'localhost', 'bike_app'@'127.0.0.1';
GRANT ALL PRIVILEGES ON bike_reloc_test.* TO 'bike_app'@'localhost', 'bike_app'@'127.0.0.1';
FLUSH PRIVILEGES;
