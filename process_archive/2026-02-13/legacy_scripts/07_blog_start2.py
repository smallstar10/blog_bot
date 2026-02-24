import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver import ActionChains

# 1. 세션 정보 유지
NID_AUT = "nYrC59yxhA2liN2ngX9+ZSWsBAI8XekobhBYKj8B8x3N+nCFeReWkhupFuDW78in"
NID_SES = "AAAB1K2OZ20LqGFvjZUna0Gx5Y3uskekHgAs++17jZjn6OtL00XIVv6v5Umatz0IAUyzXvbQ7zkPHWC6z/f2EU6Q2VFnRdpnmSITdw6dgV98ahn3qQBJAXit823qUaxVt7Bftja6pKhR6qG6ODdEd2LAd3m6U7KEc05qHkJF5zL7MjJDYYSceKLCPWtIasvmrMyd1BDFqh+9H+65rFlKedKLfkPwJpluklK2jJXMZ9XCSsnQs37ZIOTR25UqMfyuLxCwMfJaOOB+9FVxYvMPnO2Gl1fzUKNm3fy7py1Le0XjHCDBxWWyoFkxBe4i5RM9SOOIwXqJpREoMrlL6GjIEfMddvVuhrAtMf8EwtBlC1wgq1iM5mVlM4mHdtLCggVZiyl/I/szzfZNOeNGc60iko4RaD36fZrGn/Xlz65JvF4noFDW5zof0X7Xjy/d0QN7OlgLBRYU00nzgazARoLtfyHkCTC+qnIXuAP8U5KZ0Bb8KEwWCAK7+uz9sJZXKdG9jUiLoayZcrKaIKhHAGUvLBytco2w2h772AvZp1Hz7KnDtPUq5SrgsjVgDuuBxvfne5qlomNBKmwD4WTeO15Rkfjbm+2KrYg+z8+nK/nqxCo7k6+ZSm5FszztgSOBmKvbgl5ntQ=="
NAVER_ID = "smallstar10"

def run_blog_bot():
    chrome_options = Options()
    chrome_options.add_argument('--headless')
    chrome_options.add_argument('--window-size=1920,1080')
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    
    driver = webdriver.Chrome(service=Service('/usr/bin/chromedriver'), options=chrome_options)
    wait = WebDriverWait(driver, 20)
    
    try:
        # 2. 로그인 세션 주입
        driver.get("https://www.naver.com")
        driver.add_cookie({'name': 'NID_AUT', 'value': NID_AUT, 'domain': '.naver.com'})
        driver.add_cookie({'name': 'NID_SES', 'value': NID_SES, 'domain': '.naver.com'})
        
        # 3. 글쓰기 진입 및 프레임 대기
        driver.get(f"https://blog.naver.com/{NAVER_ID}/postwrite")
        print("⏳ 에디터 및 mainFrame 대기 중...")
        wait.until(EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame")))
        time.sleep(5) # 에디터 내부 JS 로딩을 위한 여유

        # 4. 방해 팝업 제거 (JS)
        driver.execute_script("document.querySelectorAll('.se-help-panel, .se-popup-container').forEach(el => el.remove());")
        
        # 5. 제목 입력 (클릭 시퀀스 강화)
        print("✍️ 제목 영역 클릭 및 입력 중...")
        title_area = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".se-placeholder, .se-ff-nanumgothic.se-fs32")))
        actions = ActionChains(driver)
        actions.move_to_element(title_area).click().send_keys("라즈베리파이 자동 포스팅: 최종 성공 단계").perform()
        time.sleep(1)

        # 6. 본문 입력 (클릭 시퀀스 강화)
        print("✍️ 본문 영역 클릭 및 입력 중...")
        # 본문은 클릭 가능한 se-content 영역을 타겟팅
        content_area = driver.find_element(By.CSS_SELECTOR, ".se-content, .se-component-text")
        actions = ActionChains(driver)
        actions.move_to_element(content_area).click().pause(0.5).send_keys("현빈님의 가이드대로 영역 클릭 후 내용을 채웠습니다. 이제 발행만 남았습니다!").perform()
        time.sleep(2)

        # 7. 발행 시퀀스 (프레임 탈출)
        driver.switch_to.default_content()
        print("🚀 [1단계] 발행 메뉴 열기...")
        publish_menu = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".btn_publish")))
        publish_menu.click()
        time.sleep(3)

        # 8. 최종 [발행] 초록 버튼 타격
        print("🚀 [2단계] 최종 발행 버튼 타격...")
        driver.execute_script("""
            const btns = document.querySelectorAll('button, span, a');
            const target = Array.from(btns).find(el => el.innerText.trim() === '발행' && el.offsetParent !== null);
            if(target) target.click();
        """)
        
        # 9. 결과 모니터링
        print("⏳ 주소 변경 감지 중...")
        for i in range(15):
            if "postwrite" not in driver.current_url:
                print(f"🏆 드디어 발행 성공! 주소: {driver.current_url}")
                break
            time.sleep(1)

    except Exception as e:
        print(f"❌ 에러 발생: {e}")
    finally:
        driver.save_screenshot("FINAL_ACTION_CHECK.png")
        driver.quit()

if __name__ == "__main__":
    run_blog_bot()