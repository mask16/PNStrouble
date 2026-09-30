@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================
echo  용접기 트러블슈팅 대응 시스템 시작
echo  포트: 5005
echo  로컬: http://127.0.0.1:5005/
echo  외부: http://43.201.229.107:5005/
echo ========================================

python -m pip install -r requirements.txt -q
python app.py

if errorlevel 1 (
    echo.
    echo [오류] 애플리케이션 실행 중 오류가 발생했습니다.
    pause
)
