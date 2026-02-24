import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

# ==========================================
# 1. 설정 (현빈님의 최신 쿠키 확인!)
# ==========================================
NID_AUT = "nYrC59yxhA2liN2ngX9+ZSWsBAI8XekobhBYKj8B8x3N+nCFeReWkhupFuDW78in"

NID_SES = "AAAB1K2OZ20LqGFvjZUna0Gx5Y3uskekHgAs++17jZjn6OtL00XIVv6v5Umatz0IAUyzXvbQ7zkPHWC6z/f2EU6Q2VFnRdpnmSITdw6dgV98ahn3qQBJAXit823qUaxVt7Bftja6pKhR6qG6ODdEd2LAd3m6U7KEc05qHkJF5zL7MjJDYYSceKLCPWtIasvmrMyd1BDFqh+9H+65rFlKedKLfkPwJpluklK2jJXMZ9XCSsnQs37ZIOTR25UqMfyuLxCwMfJaOOB+9FVxYvMPnO2Gl1fzUKNm3fy7py1Le0XjHCDBxWWyoFkxBe4i5RM9SOOIwXqJpREoMrlL6GjIEfMddvVuhrAtMf8EwtBlC1wgq1iM5mVlM4mHdtLCggVZiyl/I/szzfZNOeNGc60iko4RaD36fZrGn/Xlz65JvF4noFDW5zof0X7Xjy/d0QN7OlgLBRYU00nzgazARoLtfyHkCTC+qnIXuAP8U5KZ0Bb8KEwWCAK7+uz9sJZXKdG9jUiLoayZcrKaIKhHAGUvLBytco2w2h772AvZp1Hz7KnDtPUq5SrgsjVgDuuBxvfne5qlomNBKmwD4WTeO15Rkfjbm+2KrYg+z8+nK/nqxCo7k6+ZSm5FszztgSOBmKvbgl5ntQ=="

NAVER_ID = "smallstar10"

def run_blog_bot():
    chrome_options = Options()
    chrome_options.add_argument('--headless')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--window-size=1920,1080') # 버튼 노출을 위해 필수
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

    service = Service(executable_path='/usr/bin/chromedriver')
    driver = webdriver.Chrome(service=service, options=chrome_options)

    try:
        # 1. 로그인 세션 유지
        driver.get("https://www.naver.com")
        time.sleep(2)
        driver.add_cookie({'name': 'NID_AUT', 'value': NID_AUT, 'domain': '.naver.com'})
        driver.add_cookie({'name': 'NID_SES', 'value': NID_SES, 'domain': '.naver.com'})
        
        # 2. 에디터 진입
        print("🚀 에디터 접속 중...")
        driver.get(f"https://blog.naver.com/{NAVER_ID}/postwrite")
        time.sleep(10)

        # ------------------------------------------
        # 핵심 1: 팝업 강제 삭제 (현빈님이 성공하신 방식)
        # ------------------------------------------
        print("🧹 도움말 팝업 및 방해 요소 제거...")
        driver.execute_script("""
            const popups = document.querySelectorAll('.se-help-panel, .se-popup-container, .se-help-panel-close-button');
            popups.forEach(p => p.remove());
        """)
        time.sleep(1)

        # ------------------------------------------
        # 핵심 2: iframe 전환 (에러 방지형)
        # ------------------------------------------
        try:
            driver.switch_to.frame("mainFrame")
            print("✅ mainFrame 전환 성공")
        except Exception as e:
            print(f"⚠️ mainFrame 전환 스킵 (이미 진입했거나 필요 없음): {e}")

        # ------------------------------------------
        # 3. 데이터 입력 (JS 강제 주입)
        # ------------------------------------------
        print("✍️ 콘텐츠 입력 중...")
        driver.execute_script("""
            // 제목
            const title = document.querySelector('.se-ff-nanumgothic.se-fs32') || document.querySelector('.se-placeholder');
            if(title) title.innerText = '라즈베리파이 자동화 최종 성공';
            
            // 본문
            const content = document.querySelector('.se-content');
            if(content) content.innerHTML = '<p>팝업 에러와 프레임 에러를 모두 극복하고 올리는 첫 자동 포스팅입니다.</p>';
        """)
        time.sleep(2)


        # ------------------------------------------
        # 4. 발행 시퀀스 (강화 버전)
        # ------------------------------------------
        print("🚀 [1단계] 상단 발행 버튼 클릭...")
        driver.execute_script("""
            const pubBtn = document.querySelector('.text_publish') || document.querySelector('.btn_publish');
            if(pubBtn) {
                pubBtn.scrollIntoView(); // 버튼 위치로 이동
                pubBtn.click();
            }
        """)
        time.sleep(3) # 설정 레이어가 뜰 때까지 대기

        print("🚀 [2단계] 최종 발행 버튼 클릭...")
        # 네이버 최종 버튼은 클래스명이 .btn_confirm 혹은 .publish_btn__m9999 등 유동적입니다.
        # 가장 확실한 건 '발행'이라는 텍스트가 들어간 버튼을 직접 타격하는 겁니다.
        driver.execute_script("""
            const buttons = document.querySelectorAll('button');
            const finalBtn = Array.from(buttons).find(b => b.textContent.includes('발행') && b.offsetParent !== null);
            if(finalBtn) {
                finalBtn.click();
                console.log('Final Click Sent');
            }
        """)

        # ------------------------------------------
        # 핵심 3: 전송 완료 대기 (중요!)
        # ------------------------------------------
        print("⏳ 서버 전송 대기 중 (15초)...")
        # 글이 실제로 등록되고 페이지가 리다이렉트될 시간을 줍니다.
        time.sleep(15) 

        # 마지막으로 찍힌 사진이 '글 목록'인지 확인해 보세요.
        driver.save_screenshot("after_publish_check.png")
        print("📸 최종 전송 후 화면을 'after_publish_check.png'로 저장했습니다.")

    except Exception as e:
        print(f"🔥 최종 에러: {e}")
        driver.save_screenshot("error_at_the_end.png")
    finally:
        driver.quit()


if __name__ == "__main__":
    run_blog_bot()