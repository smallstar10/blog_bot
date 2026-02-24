import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

# 1. 세션 정보 (현빈님 정보 유지)
NID_AUT = "nYrC59yxhA2liN2ngX9+ZSWsBAI8XekobhBYKj8B8x3N+nCFeReWkhupFuDW78in"
NID_SES = "AAAB1K2OZ20LqGFvjZUna0Gx5Y3uskekHgAs++17jZjn6OtL00XIVv6v5Umatz0IAUyzXvbQ7zkPHWC6z/f2EU6Q2VFnRdpnmSITdw6dgV98ahn3qQBJAXit823qUaxVt7Bftja6pKhR6qG6ODdEd2LAd3m6U7KEc05qHkJF5zL7MjJDYYSceKLCPWtIasvmrMyd1BDFqh+9H+65rFlKedKLfkPwJpluklK2jJXMZ9XCSsnQs37ZIOTR25UqMfyuLxCwMfJaOOB+9FVxYvMPnO2Gl1fzUKNm3fy7py1Le0XjHCDBxWWyoFkxBe4i5RM9SOOIwXqJpREoMrlL6GjIEfMddvVuhrAtMf8EwtBlC1wgq1iM5mVlM4mHdtLCggVZiyl/I/szzfZNOeNGc60iko4RaD36fZrGn/Xlz65JvF4noFDW5zof0X7Xjy/d0QN7OlgLBRYU00nzgazARoLtfyHkCTC+qnIXuAP8U5KZ0Bb8KEwWCAK7+uz9sJZXKdG9jUiLoayZcrKaIKhHAGUvLBytco2w2h772AvZp1Hz7KnDtPUq5SrgsjVgDuuBxvfne5qlomNBKmwD4WTeO15Rkfjbm+2KrYg+z8+nK/nqxCo7k6+ZSm5FszztgSOBmKvbgl5ntQ=="
NAVER_ID = "smallstar10"

def solve_blog():
    chrome_options = Options()
    # chrome_options.add_argument('--headless') # 일단 유지하되 실패 시 제거 고려
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--window-size=1920,1080')
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    
    driver = webdriver.Chrome(service=Service('/usr/bin/chromedriver'), options=chrome_options)
    
    try:
        driver.get("https://www.naver.com")
        driver.add_cookie({'name': 'NID_AUT', 'value': NID_AUT, 'domain': '.naver.com'})
        driver.add_cookie({'name': 'NID_SES', 'value': NID_SES, 'domain': '.naver.com'})
        
        driver.get(f"https://blog.naver.com/{NAVER_ID}/postwrite")
        
        # 2. [핵심] mainFrame 진입 무한 재시도 루프
        print("⏳ mainFrame 동기화 시도 중...")
        frame_success = False
        for i in range(20): # 최대 20번(약 10~20초) 시도
            try:
                driver.switch_to.frame("mainFrame")
                frame_success = True
                print(f"✅ {i+1}회차 시도 끝에 mainFrame 진입 성공!")
                break
            except:
                print(f"🔄 프레임 대기 중... ({i+1}/20)")
                time.sleep(1)
        
        if not frame_success:
            print("❌ 프레임 진입 실패. 페이지 구조가 변경되었거나 로딩이 너무 늦습니다.")
            return

        # 3. 방해물 제거 및 글쓰기 (가장 강력한 JS 주입)
        driver.execute_script("""
            // 팝업 제거
            document.querySelectorAll('.se-help-panel, .se-popup-container').forEach(el => el.remove());
            
            // 제목 주입
            const title = document.querySelector('.se-ff-nanumgothic.se-fs32') || document.querySelector('.se-placeholder');
            if(title) {
                title.innerText = "라즈베리파이 자동화: 지루한 반복을 끝내는 법";
                title.dispatchEvent(new Event('input', {bubbles:true}));
            }
            
            // 본문 주입
            const content = document.querySelector('.se-content');
            if(content) {
                content.innerHTML = "<p>수많은 시행착오 끝에 드디어 프레임 제어에 성공했습니다.</p>";
                content.dispatchEvent(new Event('input', {bubbles:true}));
            }
        """)
        time.sleep(3)

        # 4. 발행 버튼 타격 (프레임 탈출)
        driver.switch_to.default_content()
        driver.execute_script("document.querySelector('.btn_publish').click();")
        time.sleep(2)
        
        # 5. 최종 발행 확인
        driver.execute_script("""
            const btns = document.querySelectorAll('button, span');
            const target = Array.from(btns).find(b => b.innerText.trim() === '발행' && b.offsetParent !== null);
            if(target) target.click();
        """)
        
        print("🚀 발행 프로세스 완료. 결과를 확인하세요.")
        time.sleep(5)
        print(f"🏁 현재 주소: {driver.current_url}")

    except Exception as e:
        print(f"🔥 치명적 에러: {e}")
    finally:
        driver.save_screenshot("FINAL_DEBUG.png")
        driver.quit()

if __name__ == "__main__":
    solve_blog()