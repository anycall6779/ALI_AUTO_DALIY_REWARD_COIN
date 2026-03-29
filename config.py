"""
AliExpress 일일 출석체크 자동화 - 설정 파일
"""
import os

# ===== 경로 설정 =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIES_DIR = os.path.join(BASE_DIR, "cookies")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
COOKIE_FILE = os.path.join(COOKIES_DIR, "ali_cookies.json")
CHROME_PROFILE_DIR = os.path.join(BASE_DIR, "chrome_profile")  # 고정 브라우저 프로필

# ===== URL 설정 =====
ALIEXPRESS_HOME = "https://www.aliexpress.com"
COIN_PAGE_URL = "https://www.aliexpress.com/p/coin-pc-index/index.html"
LOGIN_URL = "https://login.aliexpress.com/"

# ===== 타이밍 설정 (초) =====
PAGE_LOAD_WAIT = 10          # 페이지 로드 대기 시간
ELEMENT_WAIT = 10            # 요소 찾기 대기 시간
LOGIN_TIMEOUT = 300          # 수동 로그인 대기 시간 (5분)
AFTER_CLICK_WAIT = 5         # 체크인 클릭 후 대기 시간
RANDOM_DELAY_MIN = 2         # 랜덤 딜레이 최소 (봇 탐지 방지)
RANDOM_DELAY_MAX = 5         # 랜덤 딜레이 최대

# ===== 브라우저 설정 =====
HEADLESS_MODE = False        # True: 브라우저 숨김, False: 브라우저 표시
WINDOW_WIDTH = 1400
WINDOW_HEIGHT = 900

# ===== 스케줄러 설정 =====
SCHEDULE_HOUR = 9            # 매일 실행할 시간 (24시간 형식)
SCHEDULE_MINUTE = 0          # 분

# ===== 로그 설정 =====
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
