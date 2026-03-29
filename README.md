# AliExpress Daily Coin Check-in Automation

This script automates the daily coin collection (check-in) process on AliExpress using Python, Selenium, and `undetected-chromedriver`. 

## Features
- **Auto-Login:** Initial manual login saves your session cookies and Chrome profile to bypass captchas and repetitive logins on subsequent runs.
- **Undetected ChromeDriver:** Evades basic bot detection.
- **Headless Mode Support:** Can run in the background without opening a visible browser window.
- **Task Scheduler Integration:** Included `.bat` scripts make it easy to set up daily automatic execution on Windows.

## Setup Requirements

1. **Python 3.8+** installed
2. Install required packages:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### 1. Initial Setup & First Run
Run the script manually for the first time:
```bash
python ali_checkin.py
```
- A Chrome window will open.
- Log in to your AliExpress account manually.
- Once logged in, the script will detect your session, save the cookies into the `cookies/` folder, save the profile to `chrome_profile/`, and perform the first check-in.

### 2. General Run
You can use the included `.bat` file to run the script:
- Double-click `run_checkin.bat`

### 3. Windows Task Scheduler (Daily Automation)
To run the script automatically every day (e.g., at 9:00 AM):
- Right-click `setup_scheduler.bat` and select **"Run as Administrator"**.
- The script will now run automatically in the background daily. (Note: You can change the time by modifying `config.py` or editing the task in Windows Task Scheduler).

## Configuration
You can configure timings, headless mode, window size, and scheduled time inside `config.py`.

## Disclaimer
*Note: This project is for educational purposes only. Automated interaction with AliExpress may violate their Terms of Service. Use at your own risk.*
