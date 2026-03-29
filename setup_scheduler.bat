@echo off
chcp 65001 > nul
title Windows 작업 스케줄러 등록

echo ============================================================
echo   AliExpress 출석체크 - 작업 스케줄러 자동 등록
echo ============================================================
echo.

:: 관리자 권한 확인
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [!] 관리자 권한이 필요합니다.
    echo     이 파일을 마우스 오른쪽 버튼 클릭 → "관리자 권한으로 실행" 해 주세요.
    echo.
    pause
    exit /b 1
)

set TASK_NAME=AliExpress_DailyCheckin
set SCRIPT_DIR=%~dp0
set PYTHON_PATH=python
set SCRIPT_PATH=%SCRIPT_DIR%ali_checkin.py

:: 기존 작업 삭제 (있으면)
schtasks /delete /tn "%TASK_NAME%" /f >nul 2>&1

:: 매일 오전 9시에 실행하도록 등록
schtasks /create /tn "%TASK_NAME%" /tr "\"%PYTHON_PATH%\" \"%SCRIPT_PATH%\" --headless" /sc daily /st 09:00 /rl highest /f

if %errorLevel% equ 0 (
    echo.
    echo ============================================================
    echo   [✓] 작업 스케줄러 등록 완료!
    echo   - 작업 이름: %TASK_NAME%
    echo   - 실행 시간: 매일 오전 09:00
    echo   - 스크립트: %SCRIPT_PATH%
    echo ============================================================
    echo.
    echo   * 시간을 변경하려면 Windows 작업 스케줄러에서 수정하세요.
    echo   * "작업 스케줄러" 검색 → "%TASK_NAME%" 찾기 → 속성 수정
    echo.
) else (
    echo.
    echo [✗] 작업 스케줄러 등록 실패!
    echo     수동으로 등록해 주세요:
    echo     1. Windows 검색에서 "작업 스케줄러" 열기
    echo     2. "기본 작업 만들기" 클릭
    echo     3. 매일 09:00에 다음 명령 실행:
    echo        python "%SCRIPT_PATH%"
)

echo.
pause
