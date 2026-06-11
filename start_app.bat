@echo off
title FPL Manager Launcher
echo ===================================================
echo   FPL Manager AI 감독 웹 서버를 실행합니다...
echo ===================================================
echo.

:: 1. 브라우저로 대시보드 주소 먼저 실행
echo 기본 브라우저에서 대시보드 주소를 먼저 엽니다...
start http://127.0.0.1:5000
echo.

:: 2. py 구동 시도
echo [1단계] py 명령어로 웹 서버 실행을 시도합니다...
py app.py
if %errorlevel% neq 0 (
    echo.
    echo 'py' 실행 실패. [2단계] python 명령어로 다시 구동을 시도합니다...
    echo.
    python app.py
)

:: 3. 둘 다 실패할 경우 에러 가이드 출력
if %errorlevel% neq 0 (
    echo.
    echo ===================================================
    echo [오류] Python이 컴퓨터에 설치되지 않았거나 PATH 설정이 안 되었습니다.
    echo.
    echo 해결 방법:
    echo 1. fpl_manager 폴더 내의 "python-installer.exe"를 실행합니다.
    echo 2. 설치 창 하단의 [Add python.exe to PATH] 체크박스를 꼭 체크합니다.
    echo 3. [Install Now]를 눌러 설치를 완료한 후 이 창을 닫고 다시 실행해 주세요.
    echo ===================================================
)
echo.
pause
