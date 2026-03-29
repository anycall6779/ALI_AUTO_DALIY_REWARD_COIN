"""
AliExpress 일일 출석체크 자동화 - 쿠키 관리 모듈
쿠키를 JSON 파일로 저장/로드하여 로그인 세션을 유지합니다.
"""
import json
import os
import time
import logging
from datetime import datetime

from config import COOKIES_DIR, COOKIE_FILE

logger = logging.getLogger(__name__)


def ensure_cookies_dir():
    """쿠키 저장 폴더가 없으면 생성"""
    if not os.path.exists(COOKIES_DIR):
        os.makedirs(COOKIES_DIR)
        logger.info(f"쿠키 폴더 생성: {COOKIES_DIR}")


def cookies_exist():
    """저장된 쿠키 파일이 존재하는지 확인"""
    return os.path.exists(COOKIE_FILE) and os.path.getsize(COOKIE_FILE) > 10


def save_cookies(driver):
    """
    현재 브라우저 세션의 모든 쿠키를 JSON 파일로 저장
    """
    ensure_cookies_dir()
    cookies = driver.get_cookies()

    cookie_data = {
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cookies": cookies
    }

    with open(COOKIE_FILE, "w", encoding="utf-8") as f:
        json.dump(cookie_data, f, ensure_ascii=False, indent=2)

    logger.info(f"✅ 쿠키 저장 완료 ({len(cookies)}개) → {COOKIE_FILE}")
    return True


def load_cookies(driver):
    """
    저장된 쿠키를 브라우저에 주입
    반환값: True(성공), False(실패)
    """
    if not cookies_exist():
        logger.warning("⚠️ 저장된 쿠키 파일이 없습니다.")
        return False

    try:
        with open(COOKIE_FILE, "r", encoding="utf-8") as f:
            cookie_data = json.load(f)

        cookies = cookie_data.get("cookies", [])
        saved_at = cookie_data.get("saved_at", "알 수 없음")

        logger.info(f"📂 쿠키 파일 로드 (저장 시각: {saved_at}, {len(cookies)}개)")

        # 먼저 AliExpress 도메인으로 이동해야 쿠키를 설정할 수 있음
        driver.get("https://www.aliexpress.com")
        time.sleep(2)

        loaded_count = 0
        for cookie in cookies:
            try:
                # sameSite 속성 문제 방지
                if "sameSite" in cookie:
                    if cookie["sameSite"] not in ["Strict", "Lax", "None"]:
                        cookie["sameSite"] = "None"

                # expiry가 이미 지난 쿠키는 건너뛰기
                if "expiry" in cookie:
                    if cookie["expiry"] < time.time():
                        continue

                driver.add_cookie(cookie)
                loaded_count += 1
            except Exception as e:
                # 일부 쿠키는 도메인 불일치로 실패할 수 있음
                logger.debug(f"쿠키 로드 스킵: {cookie.get('name', '?')} - {e}")

        logger.info(f"✅ 쿠키 {loaded_count}/{len(cookies)}개 로드 완료")
        return loaded_count > 0

    except (json.JSONDecodeError, KeyError) as e:
        logger.error(f"❌ 쿠키 파일 손상: {e}")
        return False


def delete_cookies():
    """저장된 쿠키 파일 삭제 (재로그인 필요 시)"""
    if os.path.exists(COOKIE_FILE):
        os.remove(COOKIE_FILE)
        logger.info("🗑️ 쿠키 파일 삭제 완료")
    else:
        logger.info("삭제할 쿠키 파일이 없습니다.")


def is_cookie_fresh(max_days=25):
    """
    쿠키가 지정된 일수 이내에 저장된 것인지 확인
    AliExpress 쿠키는 보통 30일 정도 유효
    """
    if not cookies_exist():
        return False

    try:
        with open(COOKIE_FILE, "r", encoding="utf-8") as f:
            cookie_data = json.load(f)

        saved_at_str = cookie_data.get("saved_at", "")
        if not saved_at_str:
            return False

        saved_at = datetime.strptime(saved_at_str, "%Y-%m-%d %H:%M:%S")
        days_old = (datetime.now() - saved_at).days

        if days_old > max_days:
            logger.warning(f"⚠️ 쿠키가 {days_old}일 전에 저장됨 (최대 {max_days}일)")
            return False

        logger.info(f"쿠키 신선도: {days_old}일 전 저장 (OK)")
        return True

    except Exception:
        return False
