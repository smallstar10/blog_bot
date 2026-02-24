import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

NAVER_ID = "smallstar10"

TITLE_TEXT = "✅ 제목 정상(CTRL+A 제거 버전)"
BODY_TEXT = "✅ 본문은 기존 내용만 지우고 새로 씁니다.\n팝업에서 전체선택 되는 사고를 원천 차단했습니다."

def attach():
    options = Options()
    options.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    service = Service("/usr/bin/chromedriver")
    return webdriver.Chrome(service=service, options=options)

def switch_to_mainframe(driver):
    WebDriverWait(driver, 30).until(
        EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame"))
    )

def js_scroll_center(driver, el):
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    time.sleep(0.03)

def js_click(driver, el):
    js_scroll_center(driver, el)
    driver.execute_script("arguments[0].click();", el)
    time.sleep(0.03)

def close_draft_popup_until_gone(driver, max_seconds=10):
    """
    '작성중인 글' 팝업이 보이면 '취소'를 누르고,
    팝업이 완전히 사라질 때까지 반복.
    """
    end = time.time() + max_seconds
    while time.time() < end:
        # 팝업 텍스트 존재?
        popup_exists = driver.execute_script("""
            const nodes = Array.from(document.querySelectorAll('body *'));
            return nodes.some(n => n && n.innerText && n.innerText.includes('작성중인 글'));
        """)
        if not popup_exists:
            return True

        # 취소 버튼 우선 클릭
        clicked = driver.execute_script("""
            const btns = Array.from(document.querySelectorAll('button'));
            const target = btns.find(b => (b.innerText || '').includes('취소'));
            if(target){ target.click(); return true; }
            // span 안에 '취소'가 있는 케이스
            const spans = Array.from(document.querySelectorAll('span'));
            const sp = spans.find(s => (s.innerText || '').includes('취소'));
            if(sp){
                const b = sp.closest('button');
                if(b){ b.click(); return true; }
            }
            return false;
        """)
        time.sleep(0.3)

        # 취소가 없으면 닫기/확인이라도
        if not clicked:
            driver.execute_script("""
                const btns = Array.from(document.querySelectorAll('button'));
                const t = btns.find(b => (b.innerText||'').includes('닫기') || (b.innerText||'').includes('확인'));
                if(t) t.click();
            """)
            time.sleep(0.3)

    return False

def js_set_contenteditable_text(driver, el, text):
    """
    Ctrl+A 없이 '해당 요소'만 비우고 텍스트를 넣는다.
    contenteditable/role=textbox/p 등 케이스를 최대한 커버.
    """
    js_scroll_center(driver, el)
    driver.execute_script("""
        const el = arguments[0];
        const text = arguments[1];

        // focus
        if(el.focus) el.focus();

        // 1) 내용 비우기
        // contenteditable이면 내부를 비우고
        // p 등일 수도 있으니 안전하게 textContent로 제거
        el.innerHTML = '';
        el.textContent = '';

        // 2) 텍스트 넣기 (줄바꿈 유지)
        // 줄바꿈은 <br>로
        const lines = text.split('\\n');
        for(let i=0;i<lines.length;i++){
            if(i>0) el.appendChild(document.createElement('br'));
            el.appendChild(document.createTextNode(lines[i]));
        }

        // 3) 입력 이벤트 흉내(에디터가 상태 업데이트 하도록)
        el.dispatchEvent(new InputEvent('input', {bubbles:true}));
        el.dispatchEvent(new Event('change', {bubbles:true}));
    """, el, text)
    time.sleep(0.05)

def get_title_node(driver, wait):
    title_container = wait.until(EC.presence_of_element_located(
        (By.CSS_SELECTOR, "div.se-component.se-documentTitle, div.se-documentTitle")
    ))
    nodes = title_container.find_elements(By.CSS_SELECTOR, "div[contenteditable='true'], div[role='textbox'], p")
    if not nodes:
        raise RuntimeError("제목 입력 노드 못 찾음")
    return nodes[0]

def get_body_node(driver, wait):
    # 제목(documentTitle) 아래는 제외한 첫 편집 노드
    xps = [
        "//div[(@contenteditable='true' or @role='textbox') and not(ancestor::div[contains(@class,'se-documentTitle')])][1]",
        "//p[contains(@class,'se-text-paragraph') and not(ancestor::div[contains(@class,'se-documentTitle')])][1]",
        "//div[contains(@class,'se-main-container')]//*[not(ancestor::div[contains(@class,'se-documentTitle')]) and (@contenteditable='true' or @role='textbox')][1]",
    ]
    for xp in xps:
        try:
            return wait.until(EC.presence_of_element_located((By.XPATH, xp)))
        except Exception:
            pass
    raise RuntimeError("본문 입력 노드 못 찾음")

def main():
    driver = attach()
    wait = WebDriverWait(driver, 30)

    driver.execute_script("window.open('about:blank','_blank');")
    driver.switch_to.window(driver.window_handles[-1])

    driver.get(f"https://blog.naver.com/{NAVER_ID}?Redirect=Write")
    time.sleep(1.5)

    switch_to_mainframe(driver)

    # ✅ 팝업 1차 제거(없을 때까지)
    close_draft_popup_until_gone(driver, max_seconds=12)

    # 제목
    # ✅ 팝업 2차 제거(제목 직전)
    # close_draft_popup_until_gone(driver, max_seconds=6)
    title_node = get_title_node(driver, wait)
    js_click(driver, title_node)
    js_set_contenteditable_text(driver, title_node, TITLE_TEXT)

    # 본문
    # ✅ 팝업 3차 제거(본문 직전)
    # close_draft_popup_until_gone(driver, max_seconds=6)
    body_node = get_body_node(driver, wait)
    js_click(driver, body_node)
    js_set_contenteditable_text(driver, body_node, BODY_TEXT)

    driver.save_screenshot("OK_no_ctrlA_title_body.png")
    print("✅ OK_no_ctrlA_title_body.png 저장")
    time.sleep(999)

if __name__ == "__main__":
    main()
