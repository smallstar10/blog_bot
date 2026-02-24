import time
import os
import subprocess

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from automation.config import AppConfig


def attach(cfg: AppConfig):
    mode = os.getenv("CHROME_ATTACH_MODE", "debug").strip().lower()
    service = Service(cfg.chromedriver_path)

    if mode == "direct":
        options = Options()
        options.binary_location = "/usr/bin/chromium"
        options.add_argument("--ozone-platform=x11")
        options.add_argument("--user-data-dir=/tmp/chrome_debug")
        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")
        driver = webdriver.Chrome(service=service, options=options)
        try:
            driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": True})
        except Exception:
            pass
        return driver

    options = Options()
    options.add_experimental_option("debuggerAddress", cfg.debugger_address)
    try:
        driver = webdriver.Chrome(service=service, options=options)
        # 파일 선택기를 브라우저 내부에서 인터셉트하여 OS 팝업으로 멈추는 현상 방지
        try:
            driver.execute_cdp_cmd("Page.setInterceptFileChooserDialog", {"enabled": True})
        except Exception:
            pass
        return driver
    except Exception as e:
        raise RuntimeError(
            f"Chrome 원격 디버그({cfg.debugger_address}) 연결 실패. "
            "크롬을 '--remote-debugging-port=9222 --user-data-dir=/tmp/chrome_debug'로 먼저 실행하세요."
        ) from e


def keep_only_one_tab(driver):
    handles = driver.window_handles
    if not handles:
        return
    keep = handles[0]
    for h in handles[1:]:
        try:
            driver.switch_to.window(h)
            driver.close()
        except Exception:
            pass
    driver.switch_to.window(keep)


def switch_to_mainframe(driver):
    WebDriverWait(driver, 30).until(
        EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame"))
    )


def wait_editor_ready(driver):
    wait = WebDriverWait(driver, 15)
    wait.until(
        EC.presence_of_element_located(
            (
                By.CSS_SELECTOR,
                "div.se-title-text, div.se-documentTitle, div.se-placeholder, "
                "div[contenteditable='true'][aria-label*='제목'], div[contenteditable='true'][data-placeholder*='제목']",
            )
        )
    )


def close_popup(driver):
    xps = [
        "//button[normalize-space()='취소']",
        "//button[contains(.,'닫기')]",
        "//button[contains(.,'계속')]",
        "//button[contains(.,'확인')]",
        "//span[normalize-space()='취소']/ancestor::button",
        "//span[contains(.,'닫기')]/ancestor::button",
        "//span[contains(.,'계속')]/ancestor::button",
        "//span[contains(.,'확인')]/ancestor::button",
        "//button[contains(.,'취소') and not(contains(.,'취소선'))]",
        "//span[contains(.,'취소') and not(contains(.,'취소선'))]/ancestor::button",
    ]
    deadline = time.time() + 2.0
    while time.time() < deadline:
        for xp in xps:
            try:
                for el in driver.find_elements(By.XPATH, xp):
                    if el.is_displayed() and el.is_enabled():
                        el.click()
                        time.sleep(0.15)
                        return True
            except Exception:
                pass
        time.sleep(0.1)
    return False


def _try_insert_image(driver, image_path):
    if not image_path or not os.path.exists(image_path):
        return False

    # 네이티브 파일 팝업을 띄우지 않기 위해 버튼 클릭 없이 file input에 직접 경로 전달
    inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
    if not inputs:
        # 인터셉트 활성 상태에서 사진 버튼을 눌러도 OS 팝업 없이 file input만 노출되길 기대
        photo_btn_candidates = [
            (By.CSS_SELECTOR, "button.se-toolbar-item-image"),
            (By.XPATH, "//button[contains(@aria-label,'사진')]"),
            (By.XPATH, "//button[contains(.,'사진')]"),
            (By.XPATH, "//span[contains(.,'사진')]/ancestor::button"),
        ]
        for by, sel in photo_btn_candidates:
            try:
                btn = WebDriverWait(driver, 1.2).until(EC.element_to_be_clickable((by, sel)))
                btn.click()
                break
            except Exception:
                pass

        try:
            WebDriverWait(driver, 1.8).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']"))
            )
        except Exception:
            return _try_insert_image_by_clipboard(driver, os.path.abspath(image_path))
        inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")

    abs_path = os.path.abspath(image_path)
    for file_input in inputs:
        try:
            file_input.send_keys(abs_path)
            time.sleep(1.2)
            return True
        except Exception:
            pass
    return _try_insert_image_by_clipboard(driver, abs_path)


def _try_insert_image_by_clipboard(driver, abs_path):
    ext = os.path.splitext(abs_path.lower())[1]
    mime = "image/png"
    if ext in {".jpg", ".jpeg"}:
        mime = "image/jpeg"
    elif ext == ".webp":
        mime = "image/webp"
    elif ext == ".gif":
        mime = "image/gif"

    try:
        subprocess.run(
            ["xclip", "-selection", "clipboard", "-t", mime, "-i", abs_path],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return False

    try:
        ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
        time.sleep(1.2)
        return True
    except Exception:
        return False


def _focus_editor_body(driver):
    # 본문 "끝"에 포커스를 두기 위해 마지막에 보이는 텍스트 컴포넌트를 우선 클릭
    selectors = [
        "div.se-component.se-text.se-l-default",
        "div.se-component-content",
        "div.se-main-container",
    ]
    for sel in selectors:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, sel)
            for el in reversed(elems):
                if not el.is_displayed():
                    continue
                driver.execute_script("arguments[0].scrollIntoView({block:'end'});", el)
                ActionChains(driver).move_to_element(el).click().perform()
                try:
                    ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.END).key_up(Keys.CONTROL).perform()
                except Exception:
                    pass
                return True
        except Exception:
            pass
    return False


def _move_caret_to_end(driver):
    """
    에디터 중간 클릭으로 커서가 튀는 문제를 줄이기 위해
    클릭 최소화 + Ctrl+End로 문서 끝 커서를 강제한다.
    """
    try:
        _focus_editor_body(driver)
    except Exception:
        pass
    try:
        ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.END).key_up(Keys.CONTROL).perform()
        time.sleep(0.04)
        ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.END).key_up(Keys.CONTROL).perform()
    except Exception:
        pass


def _normalize_image_items(image_paths):
    items = []
    for v in image_paths or []:
        if isinstance(v, dict):
            p = v.get("path", "")
            c = v.get("caption", "")
        else:
            p = str(v)
            c = ""
        if p:
            items.append({"path": p, "caption": c})
    return items


def _chunk_text(text: str, chunk_size=350):
    s = text or ""
    if len(s) <= chunk_size:
        return [s]
    out = []
    i = 0
    while i < len(s):
        out.append(s[i : i + chunk_size])
        i += chunk_size
    return out


def fill_title_body(
    driver,
    title_text,
    body_text,
    image_paths=None,
    insert_every=2,
    internal_links=None,
    cta_lines=None,
    append_ai_disclosure=True,
):
    actions = ActionChains(driver)
    wait = WebDriverWait(driver, 20)

    title_candidates = [
        "div.se-title-text",
        "div.se-title-text[contenteditable='true']",
        "div.se-component.se-documentTitle",
        "div.se-documentTitle",
        "div.se-placeholder",
        "div[contenteditable='true'][aria-label*='제목']",
        "div[contenteditable='true'][data-placeholder*='제목']",
        "div[contenteditable='true'][placeholder*='제목']",
    ]
    title_xpath_candidates = [
        "//*[@contenteditable='true' and contains(@aria-label,'제목')]",
        "//*[@contenteditable='true' and contains(@data-placeholder,'제목')]",
        "//*[@contenteditable='true' and contains(@placeholder,'제목')]",
        "//*[contains(@class,'se-documentTitle')]//*[@contenteditable='true']",
    ]
    title_el = None
    for sel in title_candidates:
        try:
            elems = driver.find_elements(By.CSS_SELECTOR, sel)
            elems = [x for x in elems if x.is_displayed()]
            if not elems:
                continue
            title_el = elems[0]
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", title_el)
            try:
                actions.move_to_element(title_el).click().perform()
            except Exception:
                driver.execute_script("arguments[0].click();", title_el)
            time.sleep(0.05)
            break
        except Exception:
            title_el = None
    if not title_el:
        for xp in title_xpath_candidates:
            try:
                elems = driver.find_elements(By.XPATH, xp)
                elems = [x for x in elems if x.is_displayed()]
                if not elems:
                    continue
                title_el = elems[0]
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", title_el)
                try:
                    actions.move_to_element(title_el).click().perform()
                except Exception:
                    driver.execute_script("arguments[0].click();", title_el)
                time.sleep(0.05)
                break
            except Exception:
                title_el = None
    if not title_el:
        raise RuntimeError("제목 영역 못 찾음")

    try:
        title_el.send_keys(Keys.CONTROL, "a")
        title_el.send_keys(Keys.BACKSPACE)
    except Exception:
        actions.key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
        actions.send_keys(Keys.BACKSPACE).perform()
    time.sleep(0.03)
    try:
        title_el.send_keys(title_text)
    except Exception:
        actions.send_keys(title_text).perform()
    time.sleep(0.1)

    actions.send_keys(Keys.TAB).perform()
    time.sleep(0.05)
    actions.send_keys(Keys.ENTER).perform()
    time.sleep(0.05)

    paragraphs = [p.strip() for p in (body_text or "").splitlines() if p.strip()]
    if not paragraphs:
        paragraphs = [body_text or ""]

    image_items = _normalize_image_items(image_paths)

    # 1) 본문을 먼저 끝까지 입력한다. (중간 클릭 최소화)
    for para in paragraphs:
        for part in _chunk_text(para, chunk_size=350):
            actions.send_keys(part).perform()
            time.sleep(0.02)
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        time.sleep(0.06)

    # 2) 본문 입력 완료 후 이미지/출처를 별도 섹션으로 넣는다.
    source_lines = []
    if image_items:
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("관련 이미지").perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        time.sleep(0.08)

    for item in image_items:
        inserted = _try_insert_image(driver, item["path"])
        if inserted:
            print("🖼️ 이미지 삽입 성공:", os.path.basename(item["path"]))
            actions.send_keys(Keys.ENTER).perform()
            actions.send_keys(Keys.ENTER).perform()
            time.sleep(0.12)
            if item.get("caption"):
                source_lines.append(item["caption"])
        else:
            print("⚠️ 이미지 삽입 실패:", os.path.basename(item["path"]))
            actions.send_keys(Keys.ENTER).perform()
            time.sleep(0.06)

    # 3) 출처는 이미지 아래에서 한 번에 정리
    if source_lines:
        _move_caret_to_end(driver)
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        time.sleep(0.05)
        actions.send_keys("이미지 출처").perform()
        actions.send_keys(Keys.ENTER).perform()
        for s in source_lines:
            # 번호/하이픈 리스트 자동서식 충돌을 피하려고 기호 문장으로 고정
            actions.send_keys(f"▣ {s}").perform()
            actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()

    # 4) 내부 링크 섹션
    if internal_links:
        _move_caret_to_end(driver)
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("함께 보면 좋은 글").perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        time.sleep(0.08)
        for item in internal_links:
            title = (item.get("title") or "").strip()
            url = (item.get("url") or "").strip()
            if not url:
                continue
            # 번호/목록 자동서식을 피하려고 기호 + 제목/URL 두 줄로 고정한다.
            line_title = f"▣ {title}" if title else "▣ 관련 링크"
            actions.send_keys(line_title).perform()
            actions.send_keys(Keys.ENTER).perform()
            time.sleep(0.05)
            actions.send_keys(f"링크: {url}").perform()
            actions.send_keys(Keys.ENTER).perform()
            actions.send_keys(Keys.ENTER).perform()
            time.sleep(0.06)

    # 5) CTA 섹션
    if cta_lines:
        _move_caret_to_end(driver)
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("더 많은 자료 보기").perform()
        actions.send_keys(Keys.ENTER).perform()
        for line in cta_lines:
            actions.send_keys(line).perform()
            actions.send_keys(Keys.ENTER).perform()

    # 6) 고정 문구는 옵션으로 마지막에만 추가
    if append_ai_disclosure:
        _move_caret_to_end(driver)
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys(Keys.ENTER).perform()
        actions.send_keys("이 블로그 글은 AI 자동 봇에 의하여 작성되었습니다.").perform()
        actions.send_keys(Keys.ENTER).perform()


def open_publish_layer(driver):
    wait = WebDriverWait(driver, 20)
    actions = ActionChains(driver)
    publish_btn_candidates = [
        (By.CSS_SELECTOR, "button.btn_publish"),
        (By.XPATH, "//button[contains(.,'발행')]"),
        (By.XPATH, "//span[contains(.,'발행')]/ancestor::button"),
        (By.CSS_SELECTOR, "button[aria-label*='발행']"),
    ]

    btn = None
    for by, sel in publish_btn_candidates:
        try:
            btn = wait.until(EC.element_to_be_clickable((by, sel)))
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
            time.sleep(0.08)
            actions.move_to_element(btn).pause(0.08).click().perform()
            time.sleep(0.15)
            break
        except Exception:
            btn = None

    if not btn:
        driver.save_screenshot("FAIL_no_publish_btn.png")
        raise RuntimeError("발행 버튼을 못 찾음 (FAIL_no_publish_btn.png)")

    try:
        WebDriverWait(driver, 5).until(
            EC.presence_of_element_located(
                (By.XPATH, "//*[contains(.,'발행 시간') or contains(.,'카테고리') or contains(.,'태그')]")
            )
        )
        return True
    except Exception:
        driver.save_screenshot("WARN_publish_layer_uncertain.png")
        return False


def switch_to_publish_context(driver):
    layer_xpath = (
        "//*[contains(.,'카테고리') and contains(.,'태그')]"
        " | //*[contains(.,'태그 편집') and contains(.,'발행 시간')]"
        " | //*[contains(.,'공개 설정') and contains(.,'발행 시간')]"
    )
    if driver.find_elements(By.XPATH, layer_xpath):
        return
    driver.switch_to.default_content()
    if driver.find_elements(By.XPATH, layer_xpath):
        return
    switch_to_mainframe(driver)
    if driver.find_elements(By.XPATH, layer_xpath):
        return
    raise RuntimeError("발행 레이어 컨텍스트를 찾지 못함")


def click_final_publish_human(driver):
    wait = WebDriverWait(driver, 15)
    panel = wait.until(
        EC.presence_of_element_located(
            (
                By.XPATH,
                "//*[contains(.,'카테고리') and contains(.,'태그')]"
                " | //*[contains(.,'태그 편집') and contains(.,'발행 시간')]"
                " | //*[contains(.,'공개 설정') and contains(.,'발행 시간')]",
            )
        )
    )
    btn_candidates = panel.find_elements(
        By.XPATH, ".//button[.//span[normalize-space()='발행'] or normalize-space()='발행']"
    )
    if not btn_candidates:
        raise RuntimeError("최종 발행 버튼 후보를 찾지 못함")

    btn = btn_candidates[-1]
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
    time.sleep(0.05)
    ActionChains(driver).move_to_element(btn).pause(0.08).click().perform()
    time.sleep(1.2)
    return True


def select_publish_category(driver, category_label: str):
    label = (category_label or "").strip()
    if not label:
        return False
    wait = WebDriverWait(driver, 8)
    # 카테고리 선택 박스(현재값)를 열고 옵션 클릭 시도
    open_candidates = [
        (By.XPATH, "//*[contains(.,'카테고리')]/following::button[1]"),
        (By.XPATH, "//*[contains(.,'카테고리')]/following::*[@role='button'][1]"),
        (By.XPATH, "//button[contains(@aria-label,'카테고리')]"),
    ]
    opener = None
    for by, sel in open_candidates:
        try:
            opener = wait.until(EC.element_to_be_clickable((by, sel)))
            opener.click()
            time.sleep(0.15)
            break
        except Exception:
            opener = None
    if not opener:
        return False

    option_xpaths = [
        f"//li[normalize-space()='{label}']",
        f"//button[normalize-space()='{label}']",
        f"//*[contains(@role,'option') and normalize-space()='{label}']",
        f"//*[contains(@class,'item') and normalize-space()='{label}']",
    ]
    for xp in option_xpaths:
        try:
            el = wait.until(EC.element_to_be_clickable((By.XPATH, xp)))
            el.click()
            time.sleep(0.2)
            return True
        except Exception:
            pass
    return False
