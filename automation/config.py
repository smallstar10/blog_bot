import os
from dataclasses import dataclass


@dataclass
class AppConfig:
    naver_id: str = "smallstar10"
    do_final_publish: bool = True
    use_gemma: bool = True
    gemma_model: str = "gemma-3-27b-it"
    chromedriver_path: str = "/usr/bin/chromedriver"
    debugger_address: str = "127.0.0.1:9222"
    browser_width: int = 1920
    browser_height: int = 1080
    use_images: bool = True
    image_dir: str = "/home/hyeonbin/blog_bot/assets/images"
    max_images_per_post: int = 3
    image_insert_every_paragraphs: int = 2
    use_news_topics: bool = True
    news_query: str = "경제 OR 생활 OR 건강 OR 사회 OR 기술 OR 투자"
    topic_history_path: str = "/home/hyeonbin/blog_bot/data/topic_history.jsonl"
    use_ai_images: bool = False
    ai_image_provider: str = "openai"
    ai_image_model: str = "gpt-image-1"
    ai_image_size: str = "1024x1024"
    ai_image_count: int = 2
    ai_image_dir: str = "/home/hyeonbin/blog_bot/assets/images/generated"
    use_wikimedia_images: bool = True
    wikimedia_image_dir: str = "/home/hyeonbin/blog_bot/assets/images/wikimedia"
    use_openverse_images: bool = True
    openverse_image_dir: str = "/home/hyeonbin/blog_bot/assets/images/openverse"
    use_local_images_fallback: bool = False
    gemma_retry_count: int = 5
    gemma_timeout_sec: int = 180
    use_gemini_fallback: bool = True
    gemini_model: str = "gemini-2.5-flash"
    use_web_image_fallback: bool = True
    web_image_dir: str = "/home/hyeonbin/blog_bot/assets/images/web"

    @property
    def google_api_key(self) -> str:
        return os.getenv("GOOGLE_API_KEY", "").strip()

    @property
    def openai_api_key(self) -> str:
        return os.getenv("OPENAI_API_KEY", "").strip()

    @property
    def openai_base_url(self) -> str:
        return os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")


def load_config() -> AppConfig:
    cfg = AppConfig()
    env_publish = os.getenv("DO_FINAL_PUBLISH", "").strip().lower()
    if env_publish in {"0", "false", "no"}:
        cfg.do_final_publish = False
    env_gemma = os.getenv("USE_GEMMA", "").strip().lower()
    if env_gemma in {"0", "false", "no"}:
        cfg.use_gemma = False
    env_images = os.getenv("USE_IMAGES", "").strip().lower()
    if env_images in {"0", "false", "no"}:
        cfg.use_images = False
    env_image_dir = os.getenv("IMAGE_DIR", "").strip()
    if env_image_dir:
        cfg.image_dir = env_image_dir
    env_news = os.getenv("USE_NEWS_TOPICS", "").strip().lower()
    if env_news in {"0", "false", "no"}:
        cfg.use_news_topics = False
    env_news_query = os.getenv("NEWS_QUERY", "").strip()
    if env_news_query:
        cfg.news_query = env_news_query
    env_ai_images = os.getenv("USE_AI_IMAGES", "").strip().lower()
    if env_ai_images in {"1", "true", "yes"}:
        cfg.use_ai_images = True
    if env_ai_images in {"0", "false", "no"}:
        cfg.use_ai_images = False
    env_ai_dir = os.getenv("AI_IMAGE_DIR", "").strip()
    if env_ai_dir:
        cfg.ai_image_dir = env_ai_dir
    env_retry = os.getenv("GEMMA_RETRY_COUNT", "").strip()
    if env_retry.isdigit():
        cfg.gemma_retry_count = max(1, int(env_retry))
    env_timeout = os.getenv("GEMMA_TIMEOUT_SEC", "").strip()
    if env_timeout.isdigit():
        cfg.gemma_timeout_sec = max(20, int(env_timeout))
    env_wiki_images = os.getenv("USE_WIKIMEDIA_IMAGES", "").strip().lower()
    if env_wiki_images in {"1", "true", "yes"}:
        cfg.use_wikimedia_images = True
    if env_wiki_images in {"0", "false", "no"}:
        cfg.use_wikimedia_images = False
    env_wiki_dir = os.getenv("WIKIMEDIA_IMAGE_DIR", "").strip()
    if env_wiki_dir:
        cfg.wikimedia_image_dir = env_wiki_dir
    env_openverse = os.getenv("USE_OPENVERSE_IMAGES", "").strip().lower()
    if env_openverse in {"1", "true", "yes"}:
        cfg.use_openverse_images = True
    if env_openverse in {"0", "false", "no"}:
        cfg.use_openverse_images = False
    env_openverse_dir = os.getenv("OPENVERSE_IMAGE_DIR", "").strip()
    if env_openverse_dir:
        cfg.openverse_image_dir = env_openverse_dir
    env_local_fallback = os.getenv("USE_LOCAL_IMAGES_FALLBACK", "").strip().lower()
    if env_local_fallback in {"1", "true", "yes"}:
        cfg.use_local_images_fallback = True
    if env_local_fallback in {"0", "false", "no"}:
        cfg.use_local_images_fallback = False
    env_gemini_fb = os.getenv("USE_GEMINI_FALLBACK", "").strip().lower()
    if env_gemini_fb in {"1", "true", "yes"}:
        cfg.use_gemini_fallback = True
    if env_gemini_fb in {"0", "false", "no"}:
        cfg.use_gemini_fallback = False
    env_web_fb = os.getenv("USE_WEB_IMAGE_FALLBACK", "").strip().lower()
    if env_web_fb in {"1", "true", "yes"}:
        cfg.use_web_image_fallback = True
    if env_web_fb in {"0", "false", "no"}:
        cfg.use_web_image_fallback = False
    env_web_dir = os.getenv("WEB_IMAGE_DIR", "").strip()
    if env_web_dir:
        cfg.web_image_dir = env_web_dir
    return cfg
