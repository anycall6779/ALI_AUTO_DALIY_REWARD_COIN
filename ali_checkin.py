"""
AliExpress 일일 출석체크 자동화 프로그램
==========================================
- 최초 실행: 브라우저 열기 → 수동 로그인 → 쿠키 저장
- 이후 실행: 저장된 쿠키로 자동 로그인 → 출석체크
"""
import os
import sys
import time
import random
import logging
import subprocess
from datetime import datetime

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
    WebDriverException,
)

from config import (
    COIN_PAGE_URL, LOGIN_URL, ALIEXPRESS_HOME,
    PAGE_LOAD_WAIT, ELEMENT_WAIT, LOGIN_TIMEOUT,
    AFTER_CLICK_WAIT, RANDOM_DELAY_MIN, RANDOM_DELAY_MAX,
    HEADLESS_MODE, WINDOW_WIDTH, WINDOW_HEIGHT,
    LOGS_DIR, LOG_FORMAT, LOG_DATE_FORMAT,
    CHROME_PROFILE_DIR,
)
from cookie_manager import (
    cookies_exist, save_cookies, load_cookies,
    is_cookie_fresh, delete_cookies,
)


# ===== 로깅 설정 =====
def setup_logging():
    """날짜별 로그 파일 + 콘솔 출력 설정"""
    if not os.path.exists(LOGS_DIR):
        os.makedirs(LOGS_DIR)

    today = datetime.now().strftime("%Y-%m-%d")
    log_file = os.path.join(LOGS_DIR, f"checkin_{today}.log")

    # 루트 로거 설정
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    # 기존 핸들러 제거 (중복 방지)
    root_logger.handlers.clear()

    # 파일 핸들러
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
    root_logger.addHandler(file_handler)

    # 콘솔 핸들러
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT))
    root_logger.addHandler(console_handler)

    return logging.getLogger(__name__)


logger = setup_logging()


def get_chrome_version():
    """시스템에 설치된 Chrome의 메이저 버전 번호를 감지"""
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Google\Chrome\BLBeacon")
        version, _ = winreg.QueryValueEx(key, "version")
        winreg.CloseKey(key)
        major = int(version.split(".")[0])
        logger.info(f"🔍 Chrome 버전 감지: {version} (메이저: {major})")
        return major
    except Exception:
        pass
    try:
        result = subprocess.run(
            ['reg', 'query', r'HKLM\SOFTWARE\Google\Chrome\BLBeacon', '/v', 'version'],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            for line in result.stdout.split('\n'):
                if 'version' in line.lower():
                    version = line.strip().split()[-1]
                    major = int(version.split(".")[0])
                    logger.info(f"🔍 Chrome 버전 감지: {version} (메이저: {major})")
                    return major
    except Exception:
        pass
    logger.warning("⚠️ Chrome 버전을 감지할 수 없습니다. 자동 감지 모드 사용")
    return None


def create_driver():
    """undetected-chromedriver로 Chrome 브라우저 생성 (고정 프로필 사용)"""
    logger.info("🌐 Chrome 브라우저 시작 중...")

    # 고정 프로필 디렉토리 생성
    if not os.path.exists(CHROME_PROFILE_DIR):
        os.makedirs(CHROME_PROFILE_DIR)
        logger.info(f"📁 Chrome 프로필 폴더 생성: {CHROME_PROFILE_DIR}")

    options = uc.ChromeOptions()

    # 기본 옵션
    options.add_argument(f"--window-size={WINDOW_WIDTH},{WINDOW_HEIGHT}")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-notifications")
    options.add_argument("--lang=ko-KR")

    # Headless 모드
    if HEADLESS_MODE:
        options.add_argument("--headless=new")

    try:
        chrome_major = get_chrome_version()
        if chrome_major:
            driver = uc.Chrome(
                options=options,
                version_main=chrome_major,
                user_data_dir=CHROME_PROFILE_DIR,  # 고정 프로필 → 로그인 상태 유지
            )
        else:
            driver = uc.Chrome(
                options=options,
                user_data_dir=CHROME_PROFILE_DIR,
            )
        driver.set_page_load_timeout(30)
        logger.info("✅ 브라우저 시작 완료 (고정 프로필 사용)")
        return driver
    except WebDriverException as e:
        logger.error(f"❌ 브라우저 시작 실패: {e}")
        raise


def random_delay(min_sec=None, max_sec=None):
    """봇 탐지 방지를 위한 랜덤 대기"""
    min_sec = min_sec or RANDOM_DELAY_MIN
    max_sec = max_sec or RANDOM_DELAY_MAX
    delay = random.uniform(min_sec, max_sec)
    time.sleep(delay)


def safe_quit_driver(driver):
    """
    브라우저를 안전하게 종료
    undetected-chromedriver의 Windows WinError 6 핸들 오류 우회
    """
    if driver is None:
        return

    try:
        try:
            driver.close()
        except Exception:
            pass
        try:
            driver.quit()
        except OSError:
            pass
        except Exception:
            pass
    except Exception:
        pass
    finally:
        try:
            if hasattr(driver, 'service') and hasattr(driver.service, 'process'):
                pid = driver.service.process.pid
                subprocess.run(
                    ['taskkill', '/F', '/PID', str(pid)],
                    capture_output=True, timeout=5
                )
        except Exception:
            pass

    logger.info("🔒 브라우저 종료 완료")


def is_browser_alive(driver):
    """브라우저 연결이 살아있는지 확인"""
    try:
        _ = driver.current_url
        return True
    except Exception:
        return False


# ===== 로그인 관련 =====
def check_login_on_current_page(driver):
    """
    현재 페이지에서 로그인 여부를 확인 (페이지 이동 없이!)
    홈페이지, 코인 페이지 등 어느 aliexpress 페이지에서든 동작
    """
    try:
        current_url = driver.current_url.lower()

        # 로그인/패스포트 페이지에 있으면 아직 로그인 안 됨
        if "login" in current_url or "passport" in current_url:
            return False

        # AliExpress 페이지가 아니면 확인 불가
        if "aliexpress" not in current_url:
            return False

        # DOM 기반 로그인 확인
        js_check = """
        return (function() {
            var body = document.body;
            if (!body) return null;
            var text = body.innerText || '';
            
            // 헤더에 'Hi,' → 로그인됨
            if (text.indexOf('Hi,') !== -1 && text.indexOf('Sign in') === -1) return 'Hi header';
            
            // 'My Orders' 보이면 로그인됨
            if (text.indexOf('My Orders') !== -1) return 'My Orders';
            
            // 코인 페이지 특유의 로그인 상태
            if (text.indexOf('My coins') !== -1) return 'My coins';
            if (text.indexOf('day streak') !== -1) return 'day streak';
            if (text.indexOf('Come back tomorrow') !== -1) return 'Come back tomorrow';
            if (text.indexOf('Check in') !== -1 && text.indexOf('coin') !== -1) return 'Check in on coin page';
            
            // daily-sign 요소 존재
            var dailySign = document.querySelector('.daily-sign');
            if (dailySign) return 'daily-sign element';
            
            // 아바타/계정 요소 확인
            var avatar = document.querySelector('[class*="avatar"], [class*="user-name"], [class*="my-account-name"]');
            if (avatar && avatar.textContent && avatar.textContent.trim().length > 0) return 'avatar element';
            
            return null;
        })();
        """
        result = driver.execute_script(js_check)
        if result:
            logger.info(f"✅ 로그인 감지됨: {result}")
            return True

        return False

    except WebDriverException as e:
        err_msg = str(e).lower()
        if "disconnected" in err_msg or "not reachable" in err_msg:
            raise  # 브라우저 연결 끊김은 상위에서 처리
        return False
    except Exception:
        return False


def check_login_on_coin_page(driver):
    """
    코인 페이지에서 로그인 및 체크인 가능 여부 확인
    이 함수는 코인 페이지에 이미 있을 때만 호출해야 함
    """
    try:
        current_url = driver.current_url.lower()

        # 코인 페이지에서 로그인 페이지로 리다이렉트되었으면 로그인 안 됨
        if "login" in current_url or "passport" in current_url:
            logger.info("❌ 코인 페이지 → 로그인 페이지로 리다이렉트됨")
            return False

        js_check = """
        return (function() {
            var body = document.body;
            if (!body) return {logged: false, reason: 'no body'};
            var text = body.innerText || '';
            
            if (text.indexOf('day streak') !== -1) return {logged: true, reason: 'day streak found'};
            if (text.indexOf('My coins') !== -1) return {logged: true, reason: 'My coins found'};
            if (text.indexOf('Check in') !== -1) return {logged: true, reason: 'Check in button found'};
            if (text.indexOf('Come back tomorrow') !== -1) return {logged: true, reason: 'already checked in'};
            
            var dailySign = document.querySelector('.daily-sign');
            if (dailySign) return {logged: true, reason: 'daily-sign element found'};
            
            var checkinBody = document.querySelector('.checkin-body');
            if (checkinBody) return {logged: true, reason: 'checkin-body element found'};
            
            if (window.location.href.indexOf('login') !== -1 || window.location.href.indexOf('passport') !== -1) {
                return {logged: false, reason: 'on login page'};
            }
            
            return {logged: false, reason: 'no login indicators found'};
        })();
        """
        result = driver.execute_script(js_check)
        if result and result.get('logged'):
            logger.info(f"✅ 코인 페이지 로그인 확인: {result.get('reason', '')}")
            return True
        else:
            reason = result.get('reason', 'unknown') if result else 'script returned None'
            logger.info(f"❌ 코인 페이지 로그인 안 됨: {reason}")
            return False

    except Exception as e:
        logger.warning(f"코인 페이지 로그인 확인 중 오류: {e}")
        return False


def wait_for_manual_login(driver):
    """
    사용자가 수동으로 로그인할 때까지 대기
    
    핵심: 로그인 중에는 절대 페이지를 리다이렉트하지 않음!
    홈페이지에서 로그인 상태만 체크하고, 로그인 확인 후에만 코인 페이지로 이동
    """
    logger.info("=" * 60)
    logger.info("🔑 수동 로그인이 필요합니다!")
    logger.info("   브라우저에서 AliExpress에 로그인해 주세요.")
    logger.info(f"   ({LOGIN_TIMEOUT}초 이내에 완료해 주세요)")
    logger.info("=" * 60)

    # AliExpress 홈페이지로 이동
    try:
        driver.get(ALIEXPRESS_HOME)
        time.sleep(5)
    except Exception as e:
        logger.warning(f"홈페이지 이동 실패: {e}")

    # 로그인 완료 대기
    start_time = time.time()
    check_interval = 5
    last_status_log = -30
    login_detected = False

    while time.time() - start_time < LOGIN_TIMEOUT:
        elapsed = int(time.time() - start_time)
        remaining = LOGIN_TIMEOUT - elapsed

        # 30초마다 상태 로그
        if elapsed - last_status_log >= 30:
            logger.info(f"⏳ 로그인 대기 중... (남은 시간: {remaining}초)")
            last_status_log = elapsed

        # 브라우저 연결 확인
        if not is_browser_alive(driver):
            logger.error("❌ 브라우저 연결이 끊겼습니다.")
            return False

        try:
            # 현재 페이지에서만 로그인 상태 확인 (리다이렉트 없음!)
            if check_login_on_current_page(driver):
                login_detected = True
                logger.info("🎉 로그인이 감지되었습니다! 코인 페이지로 이동합니다...")
                break
        except WebDriverException:
            logger.error("❌ 브라우저 연결이 끊겼습니다.")
            return False

        time.sleep(check_interval)

    if not login_detected:
        logger.error("❌ 로그인 시간 초과!")
        return False

    # 로그인 확인 후 코인 페이지로 이동
    try:
        time.sleep(2)
        driver.get(COIN_PAGE_URL)
        time.sleep(PAGE_LOAD_WAIT + 5)  # SPA 로드 여유

        if check_login_on_coin_page(driver):
            logger.info("✅ 코인 페이지 로그인 확인 완료!")
            return True

        # 한 번 더 시도
        logger.info("⏳ 코인 페이지 재로딩...")
        driver.refresh()
        time.sleep(PAGE_LOAD_WAIT + 5)

        if check_login_on_coin_page(driver):
            logger.info("✅ 코인 페이지 로그인 확인 완료! (재시도)")
            return True

        # 그래도 실패하면 쿠키는 저장하고 실패 반환
        logger.warning("⚠️ 코인 페이지에서 로그인 확인 실패. 쿠키는 저장합니다.")
        save_cookies(driver)
        return False

    except Exception as e:
        logger.error(f"코인 페이지 이동 중 오류: {e}")
        return False


# ===== 출석체크 관련 =====
def check_already_checked_in(driver):
    """이미 출석체크를 했는지 확인"""
    try:
        js_check = """
        return (function() {
            var body = document.body;
            if (!body) return false;
            var text = body.innerText || '';
            
            if (text.indexOf('Come back tomorrow') !== -1) return true;
            if (text.indexOf('내일 다시 오세요') !== -1) return true;
            if (text.indexOf('明天再来') !== -1) return true;
            
            // day-card의 checked 상태 확인 — 오늘 체크인 버튼이 없으면 완료
            var checkedCards = document.querySelectorAll('.day-card.checked');
            if (checkedCards.length > 0) {
                var checkInBtn = document.querySelector('[class*="checkin-btn"], [class*="check-in-btn"]');
                if (!checkInBtn) return true;
            }
            
            return false;
        })();
        """
        result = driver.execute_script(js_check)
        if result:
            return True

        # 폴백: 페이지 소스 확인
        page_source = driver.page_source.lower()
        for indicator in ["come back tomorrow", "내일 다시 오세요", "明天再来"]:
            if indicator.lower() in page_source:
                return True

        return False
    except Exception as e:
        logger.warning(f"출석 상태 확인 중 오류: {e}")
        return False


def find_and_click_checkin(driver):
    """
    출석체크 버튼을 찾아서 클릭
    여러 전략을 순차적으로 시도
    """
    strategies = [
        _strategy_javascript_smart_click,
        _strategy_css_selector,
        _strategy_text_search,
        _strategy_javascript_click,
        _strategy_checkin_body_click,
    ]

    for i, strategy in enumerate(strategies, 1):
        logger.info(f"🔍 체크인 버튼 찾기 전략 #{i}: {strategy.__doc__}")
        try:
            result = strategy(driver)
            if result:
                logger.info(f"✅ 전략 #{i} 성공!")
                return True
        except Exception as e:
            logger.debug(f"전략 #{i} 실패: {e}")
            continue

    logger.error("❌ 모든 전략으로 체크인 버튼을 찾지 못했습니다.")
    return False


def _strategy_javascript_smart_click(driver):
    """JavaScript로 day-card 중 체크 안 된 첫 번째 카드 클릭"""
    js_code = """
    return (function() {
        // 1. day-card 중 아직 체크 안 된 카드 찾기
        var cards = document.querySelectorAll('.day-card');
        for (var i = 0; i < cards.length; i++) {
            var card = cards[i];
            var cls = card.className || '';
            if (cls.indexOf('checked') === -1) {
                var btn = card.querySelector('button, [role="button"], a');
                if (btn) {
                    btn.click();
                    return 'clicked button inside day-card: ' + cls;
                }
                card.click();
                return 'clicked day-card: ' + cls;
            }
        }
        
        // 2. checkin-body 내부에서 버튼 찾기
        var checkinBody = document.querySelector('.checkin-body');
        if (checkinBody) {
            var btns = checkinBody.querySelectorAll('button, [role="button"], div[class*="btn"]');
            for (var j = 0; j < btns.length; j++) {
                var b = btns[j];
                if (b.offsetParent !== null) {
                    b.click();
                    return 'clicked checkin-body button: ' + (b.className || b.tagName);
                }
            }
        }
        
        // 3. daily-sign 내부에서 버튼 찾기
        var dailySign = document.querySelector('.daily-sign');
        if (dailySign) {
            var signBtns = dailySign.querySelectorAll('button, [role="button"], div[class*="btn"]');
            for (var k = 0; k < signBtns.length; k++) {
                if (signBtns[k].offsetParent !== null) {
                    signBtns[k].click();
                    return 'clicked daily-sign button: ' + (signBtns[k].className || '');
                }
            }
        }
        
        // 4. "Check in" 또는 "GET" 텍스트 버튼 찾기
        var allElements = document.querySelectorAll('button, div[role="button"], a, span');
        for (var m = 0; m < allElements.length; m++) {
            var el = allElements[m];
            var txt = (el.textContent || '').trim();
            if (txt === 'Check in' || txt === 'GET' || txt === '签到' || txt === '체크인') {
                if (el.offsetParent !== null) {
                    el.click();
                    return 'clicked text button: ' + txt;
                }
            }
        }
        
        return null;
    })();
    """
    try:
        result = driver.execute_script(js_code)
        if result:
            logger.info(f"스마트 JS 클릭 성공: {result}")
            return True
    except Exception as e:
        logger.debug(f"스마트 JS 클릭 실패: {e}")
    return False


def _strategy_css_selector(driver):
    """CSS 셀렉터로 체크인 버튼 검색"""
    selectors = [
        ".checkin-body button",
        "[class*='checkin'] button",
        "[class*='check-in'] button",
        "[class*='CheckIn'] button",
        ".day-card:not(.checked) button",
        ".day-card.default:not(.nextday)",
        ".checkin-btn",
        ".check-in-btn",
        "[class*='checkin-btn']",
        "[class*='sign-btn']",
        "button[class*='checkin']",
        "button[class*='check-in']",
        "div[class*='checkin'][role='button']",
    ]

    for selector in selectors:
        try:
            elem = WebDriverWait(driver, 3).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
            )
            logger.info(f"체크인 버튼 발견: {selector}")
            random_delay(0.5, 1.5)
            elem.click()
            return True
        except (TimeoutException, NoSuchElementException):
            continue

    return False


def _strategy_text_search(driver):
    """텍스트 기반으로 체크인 버튼 검색"""
    texts = ["Check in", "Check In", "체크인", "签到", "領取", "Collect", "GET"]

    for text in texts:
        try:
            xpath = f"//*[contains(text(), '{text}') and (self::button or self::div or self::span or self::a)]"
            elements = driver.find_elements(By.XPATH, xpath)

            for elem in elements:
                if elem.is_displayed() and elem.is_enabled():
                    logger.info(f"체크인 버튼 발견 (텍스트: '{text}')")
                    random_delay(0.5, 1.5)
                    elem.click()
                    return True
        except Exception:
            continue

    return False


def _strategy_javascript_click(driver):
    """JavaScript로 체크인 버튼 검색 및 클릭"""
    js_code = """
    const selectors = [
        '[class*="checkin"]',
        '[class*="check-in"]',
        '[class*="CheckIn"]',
        '[class*="sign-in"]',
        '[class*="signin"]',
    ];

    for (const selector of selectors) {
        const elements = document.querySelectorAll(selector);
        for (const el of elements) {
            const text = el.textContent.toLowerCase();
            const isClickable = el.tagName === 'BUTTON' ||
                               el.tagName === 'A' ||
                               el.getAttribute('role') === 'button' ||
                               el.style.cursor === 'pointer' ||
                               window.getComputedStyle(el).cursor === 'pointer';

            if (isClickable && (text.includes('check') || text.includes('체크') ||
                text.includes('签到') || text.includes('collect') || text.includes('get'))) {
                el.click();
                return 'clicked: ' + el.className;
            }
        }
    }
    return null;
    """
    try:
        result = driver.execute_script(js_code)
        if result:
            logger.info(f"JS 클릭 성공: {result}")
            return True
    except Exception:
        pass
    return False


def _strategy_checkin_body_click(driver):
    """checkin-body 영역 전체 클릭 시도"""
    try:
        checkin_body = driver.find_element(By.CSS_SELECTOR, ".checkin-body")
        if checkin_body.is_displayed():
            random_delay(0.5, 1.5)

            clickable = checkin_body.find_elements(By.CSS_SELECTOR, "*")
            for el in clickable:
                try:
                    style = el.get_attribute("class") or ""
                    tag = el.tag_name.lower()
                    if tag in ["button", "a"] or "btn" in style or "click" in style:
                        el.click()
                        logger.info(f"checkin-body 내부 요소 클릭: <{tag} class='{style}'>")
                        return True
                except (ElementClickInterceptedException, Exception):
                    continue

            checkin_body.click()
            logger.info("checkin-body 영역 클릭")
            return True
    except NoSuchElementException:
        pass
    return False


def verify_checkin_success(driver):
    """체크인 클릭 후 성공 여부 확인"""
    time.sleep(AFTER_CLICK_WAIT)

    try:
        js_check = """
        return (function() {
            var body = document.body;
            if (!body) return false;
            var text = body.innerText || '';
            
            if (text.indexOf('Come back tomorrow') !== -1) return true;
            if (text.indexOf('day streak') !== -1) return true;
            if (text.indexOf('내일 다시 오세요') !== -1) return true;
            if (text.indexOf('success') !== -1) return true;
            
            var checked = document.querySelectorAll('.day-card.checked');
            if (checked.length > 0) return true;
            
            return false;
        })();
        """
        result = driver.execute_script(js_check)
        if result:
            return True

        # 폴백
        page_source = driver.page_source.lower()
        for indicator in ["come back tomorrow", "내일 다시 오세요", "明天再来", "day streak"]:
            if indicator in page_source:
                return True

    except Exception as e:
        logger.warning(f"성공 확인 중 오류: {e}")

    return False


def get_coin_count(driver):
    """현재 보유 코인 수 확인"""
    try:
        js_coin = """
        return (function() {
            var selectors = ['.mycoin-number', '[class*="mycoin"]', '[class*="my-coins"]', '[class*="coin-number"]'];
            for (var i = 0; i < selectors.length; i++) {
                var el = document.querySelector(selectors[i]);
                if (el) {
                    var text = el.innerText.replace(/[^0-9]/g, '');
                    if (text) return parseInt(text);
                }
            }
            var body = document.body ? document.body.innerText : '';
            var match = body.match(/My coins[\\s\\S]*?(\\d{2,})/);
            if (match) return parseInt(match[1]);
            match = body.match(/(\\d{2,})\\s*saves/);
            if (match) return parseInt(match[1]);
            return null;
        })();
        """
        result = driver.execute_script(js_coin)
        if result:
            return result

        coin_elem = driver.find_element(By.CSS_SELECTOR, ".mycoin-number")
        coin_text = coin_elem.text.replace("\n", "").replace(" ", "").strip()
        if coin_text.isdigit():
            return int(coin_text)
        digits = coin_elem.find_elements(By.CSS_SELECTOR, "div, span")
        coin_str = "".join([d.text.strip() for d in digits if d.text.strip().isdigit()])
        if coin_str:
            return int(coin_str)
    except Exception:
        pass
    return None


# ===== 메인 실행 =====
def run_checkin():
    """출석체크 메인 실행 함수"""
    logger.info("=" * 60)
    logger.info("🎯 AliExpress 일일 출석체크 시작")
    logger.info(f"   시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    driver = None
    success = False

    try:
        # 1. 브라우저 생성 (고정 프로필 → 로그인 상태 자동 유지)
        driver = create_driver()

        # 2. 코인 페이지로 바로 이동 (프로필에 로그인 상태가 저장되어 있으므로)
        logger.info("📄 코인 페이지로 이동 중...")
        random_delay(1, 3)
        driver.get(COIN_PAGE_URL)
        time.sleep(PAGE_LOAD_WAIT + 5)  # SPA 로드 여유

        # 3. 로그인 상태 확인
        if not check_login_on_coin_page(driver):
            # 한 번 더 새로고침 시도 (로딩 지연 대응)
            logger.info("⏳ 페이지 로딩 재시도...")
            driver.refresh()
            time.sleep(PAGE_LOAD_WAIT + 5)

            if not check_login_on_coin_page(driver):
                # 로그인 안 됨 → 수동 로그인 필요
                logger.warning("⚠️ 로그인이 필요합니다. (최초 실행 또는 세션 만료)")
                if not wait_for_manual_login(driver):
                    logger.error("❌ 로그인 실패. 프로그램 종료.")
                    return False
                # 프로필에 자동 저장되므로 쿠키 파일 저장은 백업용
                save_cookies(driver)

        # 4. 코인 페이지에 있는지 확인
        current_url = driver.current_url
        if "coin-pc-index" not in current_url:
            logger.info("📄 코인 페이지로 이동 중...")
            random_delay()
            driver.get(COIN_PAGE_URL)
            time.sleep(PAGE_LOAD_WAIT + 5)

        # 현재 코인 수 확인
        coin_count = get_coin_count(driver)
        if coin_count is not None:
            logger.info(f"💰 현재 보유 코인: {coin_count}")

        # 5. 출석 상태 확인
        if check_already_checked_in(driver):
            logger.info("ℹ️ 오늘은 이미 출석체크를 완료했습니다!")
            success = True
        else:
            # 6. 출석체크 실행
            logger.info("🖱️ 출석체크 버튼 클릭 시도...")
            random_delay()

            if find_and_click_checkin(driver):
                time.sleep(AFTER_CLICK_WAIT)

                # 7. 성공 확인
                if verify_checkin_success(driver):
                    logger.info("🎉 출석체크 성공!")
                    success = True

                    # 갱신된 코인 수 확인
                    new_coin_count = get_coin_count(driver)
                    if new_coin_count is not None:
                        logger.info(f"💰 출석체크 후 코인: {new_coin_count}")
                        if coin_count is not None:
                            earned = new_coin_count - coin_count
                            if earned > 0:
                                logger.info(f"🪙 획득 코인: +{earned}")
                else:
                    logger.warning("⚠️ 출석체크 결과를 확인할 수 없습니다. 페이지를 확인해 주세요.")
            else:
                logger.error("❌ 출석체크 버튼을 찾을 수 없습니다.")
                logger.info("   페이지 구조가 변경되었을 수 있습니다.")

    except WebDriverException as e:
        logger.error(f"❌ 브라우저 오류: {e}")
    except Exception as e:
        logger.error(f"❌ 예기치 못한 오류: {e}", exc_info=True)
    finally:
        safe_quit_driver(driver)

    logger.info("=" * 60)
    if success:
        logger.info("✅ 출석체크 프로세스 완료 (성공)")
    else:
        logger.info("❌ 출석체크 프로세스 완료 (실패)")
    logger.info("=" * 60)

    return success


def main():
    """프로그램 진입점"""
    import argparse
    import shutil

    parser = argparse.ArgumentParser(description="AliExpress 일일 출석체크 자동화")
    parser.add_argument("--reset", action="store_true", help="브라우저 프로필 및 쿠키를 삭제하고 재로그인")
    parser.add_argument("--headless", action="store_true", help="브라우저를 숨김 모드로 실행")
    args = parser.parse_args()

    if args.reset:
        # 프로필 디렉토리 삭제
        if os.path.exists(CHROME_PROFILE_DIR):
            shutil.rmtree(CHROME_PROFILE_DIR, ignore_errors=True)
            logger.info(f"🗑️ Chrome 프로필 삭제: {CHROME_PROFILE_DIR}")
        delete_cookies()
        logger.info("초기화 완료. 다시 로그인해 주세요.")

    if args.headless:
        import config
        config.HEADLESS_MODE = True

    success = run_checkin()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
