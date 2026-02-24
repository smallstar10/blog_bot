import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

# --- [설정 구간] ---
# 아까 메모한 쿠키 값을 여기에 넣으세요
NID_AUT = "nYrC59yxhA2liN2ngX9+ZSWsBAI8XekobhBYKj8B8x3N+nCFeReWkhupFuDW78in"
NID_SES = "AAAB2pYaL+gI2USXyyV8B7eoXL+L/d/Kd30cMO1dOvbklso74fiPfA1OOS+y8XqYKIebgO6aIj0UNP5LHLooaB9Q5+HGFyJiQE8Q4mu5DADSN0ie8ohaeLI228sKOsUywVCcB45hW1WVJn2E2qiOY1Q8BhA1uU/VowVlwmsmt5E0SYGwamoeL7aqWWCiBOcvtDFI7JJIFcIJLBW7fZQkUnDig+EV03i7qScX4ASEvEmSC8tWME0iUW7v0sUt4EEYUpEXtBXjIDiny1q9+rdsKq0GgX7CBWvmpLj49BhRDDu6JVchWoS9oQsQI26JGHSNzIH4nRhbW/fvrsZ7o7tZFSSVSIVxjOTGvm2EKUD1aIle3x2em32y1MtP/f1MNFaqM057d7cEKjH9Cb/2hM3HXkLglIZU10g6l+FvecZ0TW/PnQUsFbEyMC9iBN+v4nxrIcCS/WS6kOoSquAJMXJf4NC1ET4OMKgtS8Jn2zcLz2/LgUDcjo0UhrH+vWiKeaU2qsjfzTzDo22MUlKAPZTLrgfHKGiPHx6TD8wawsA/Sp+8MqvOQ2sjBosO1c4gdskI48/ljDfQEQ0DjQ0Iz2q0CZRhuax/V96LAX+SmwGQ3Zjy6BIFeCfd4sYxznMAWQgr3cICQw=="
NAVER_ID = "smallstar10"

def setup_driver():
    chrome_options = Options()
    chrome_options.add_argument('--headless') # 라즈베리파이 리소스 절약
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    service = Service(executable_path='/usr/bin/chromedriver')
    return webdriver.Chrome(service=service, options=chrome_options)

def post_to_naver(title, content):
    driver = setup_driver()
    try:
        # 1. 쿠키 주입을 위한 베이스 도메인 접속
        driver.get("https://www.naver.com")
        time.sleep(1)
        
        # 2. 쿠키 굽기
        driver.add_cookie({'name': 'NID_AUT', 'value': NID_AUT, 'domain': '.naver.com'})
        driver.add_cookie({'name': 'NID_SES', 'value': NID_SES, 'domain': '.naver.com'})
        
        # 3. 글쓰기 페이지 진입
        driver.get(f"https://blog.naver.com/{NAVER_ID}/postwrite")
        time.sleep(3)
        
        # [주의] 스마트에디터 ONE은 iframe 구조입니다. 프레임 전환이 필요함.
        # 이 부분은 네이버 에디터 버전에 따라 디테일한 조정이 필요할 수 있습니다.
        print("📡 글쓰기 페이지 접속 성공, 데이터 입력 중...")
        
        # 제목 입력 (JavaScript 활용이 가장 확실함)
        driver.execute_script(f"document.querySelector('.se-placeholder').innerText = '{title}'")
        
        # 본문 입력 및 발행 로직은 네이버 UI 업데이트에 따라 
        # 셀렉터가 자주 바뀌므로, 성공 여부를 먼저 체크합시다.
        
        print("✅ 포스팅 시뮬레이션 완료!")
        
    except Exception as e:
        print(f"❌ 오류 발생: {e}")
    finally:
        driver.quit()

if __name__ == "__main__":
    # 나중에 Gemma가 생성한 텍스트를 여기 연결할 겁니다.
    test_title = "옥천 여행에서 찾은 자동화의 영감"
    test_content = "내용은 diary.txt에서 확장된 gemma의 글이 들어갈 자리입니다."
    post_to_naver(test_title, test_content)