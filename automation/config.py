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
    topic_realtime_only: bool = True
    topic_dedup_window: int = 60
    topic_similarity_threshold: float = 0.65
    topic_domains: str = "생활,경제,건강,커리어,여행,문화,테크,스포츠"
    topic_source_google_trends: bool = True
    topic_source_google_news: bool = True
    topic_source_naver_ranking: bool = True
    topic_fetch_retry: int = 3
    topic_fetch_backoff_sec: int = 20
    style_benchmark_enabled: bool = True
    style_benchmark_every_cycles: int = 3
    style_state_path: str = "/home/hyeonbin/blog_bot/data/style_cycle_state.json"
    style_benchmark_sample_count: int = 5
    topic_dedup_full_history: bool = True
    topic_similarity_threshold_archive: float = 0.78
    internal_link_count: int = 2
    cta_youtube_url: str = ""
    cta_template_url: str = ""
    cta_contact_url: str = ""
    category_map: str = "생활:생활,경제:경제,건강:건강,커리어:커리어,여행:여행,문화:문화,테크:IT,스포츠:스포츠"
    post_outcome_path: str = "/home/hyeonbin/blog_bot/data/post_outcomes.jsonl"
    adaptive_window: int = 100
    adaptive_min_samples: int = 8
    adaptive_weight_strength: float = 0.6
    append_ai_disclosure: bool = True
    publish_naver: bool = True
    publish_tistory: bool = True
    tistory_daily_blog_name: str = "runforus"
    tistory_daily_storage_state_path: str = "/home/hyeonbin/2602_affiliate/secrets/tistory_storage_state.json"
    tistory_daily_category: str = "일상"
    tistory_daily_category_required: bool = True
    tistory_daily_visibility: str = "public"
    tistory_daily_headless: bool = True
    tistory_daily_publisher_root: str = "/home/hyeonbin/2602_affiliate"
    tistory_daily_avoid_same_topic: bool = True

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
    env_realtime_only = os.getenv("TOPIC_REALTIME_ONLY", "").strip().lower()
    if env_realtime_only in {"1", "true", "yes"}:
        cfg.topic_realtime_only = True
    if env_realtime_only in {"0", "false", "no"}:
        cfg.topic_realtime_only = False
    env_dedup_window = os.getenv("TOPIC_DEDUP_WINDOW", "").strip()
    if env_dedup_window.isdigit():
        cfg.topic_dedup_window = max(10, int(env_dedup_window))
    env_sim = os.getenv("TOPIC_SIMILARITY_THRESHOLD", "").strip()
    if env_sim:
        try:
            cfg.topic_similarity_threshold = min(0.95, max(0.30, float(env_sim)))
        except ValueError:
            pass
    env_topic_domains = os.getenv("TOPIC_DOMAINS", "").strip()
    if env_topic_domains:
        cfg.topic_domains = env_topic_domains
    env_src_trends = os.getenv("TOPIC_SOURCE_GOOGLE_TRENDS", "").strip().lower()
    if env_src_trends in {"1", "true", "yes"}:
        cfg.topic_source_google_trends = True
    if env_src_trends in {"0", "false", "no"}:
        cfg.topic_source_google_trends = False
    env_src_news = os.getenv("TOPIC_SOURCE_GOOGLE_NEWS", "").strip().lower()
    if env_src_news in {"1", "true", "yes"}:
        cfg.topic_source_google_news = True
    if env_src_news in {"0", "false", "no"}:
        cfg.topic_source_google_news = False
    env_src_naver = os.getenv("TOPIC_SOURCE_NAVER_RANKING", "").strip().lower()
    if env_src_naver in {"1", "true", "yes"}:
        cfg.topic_source_naver_ranking = True
    if env_src_naver in {"0", "false", "no"}:
        cfg.topic_source_naver_ranking = False
    env_fetch_retry = os.getenv("TOPIC_FETCH_RETRY", "").strip()
    if env_fetch_retry.isdigit():
        cfg.topic_fetch_retry = max(1, int(env_fetch_retry))
    env_backoff = os.getenv("TOPIC_FETCH_BACKOFF_SEC", "").strip()
    if env_backoff.isdigit():
        cfg.topic_fetch_backoff_sec = max(1, int(env_backoff))
    env_style_benchmark = os.getenv("STYLE_BENCHMARK_ENABLED", "").strip().lower()
    if env_style_benchmark in {"1", "true", "yes"}:
        cfg.style_benchmark_enabled = True
    if env_style_benchmark in {"0", "false", "no"}:
        cfg.style_benchmark_enabled = False
    env_style_every = os.getenv("STYLE_BENCHMARK_EVERY_CYCLES", "").strip()
    if env_style_every.isdigit():
        cfg.style_benchmark_every_cycles = max(1, int(env_style_every))
    env_style_state = os.getenv("STYLE_STATE_PATH", "").strip()
    if env_style_state:
        cfg.style_state_path = env_style_state
    env_style_sample = os.getenv("STYLE_BENCHMARK_SAMPLE_COUNT", "").strip()
    if env_style_sample.isdigit():
        cfg.style_benchmark_sample_count = max(1, int(env_style_sample))
    env_dedup_full = os.getenv("TOPIC_DEDUP_FULL_HISTORY", "").strip().lower()
    if env_dedup_full in {"1", "true", "yes"}:
        cfg.topic_dedup_full_history = True
    if env_dedup_full in {"0", "false", "no"}:
        cfg.topic_dedup_full_history = False
    env_archive_sim = os.getenv("TOPIC_SIMILARITY_THRESHOLD_ARCHIVE", "").strip()
    if env_archive_sim:
        try:
            cfg.topic_similarity_threshold_archive = min(0.98, max(0.40, float(env_archive_sim)))
        except ValueError:
            pass
    env_internal_link_count = os.getenv("INTERNAL_LINK_COUNT", "").strip()
    if env_internal_link_count.isdigit():
        cfg.internal_link_count = max(0, int(env_internal_link_count))
    env_ai_disclosure = os.getenv("APPEND_AI_DISCLOSURE", "").strip().lower()
    if env_ai_disclosure in {"1", "true", "yes"}:
        cfg.append_ai_disclosure = True
    if env_ai_disclosure in {"0", "false", "no"}:
        cfg.append_ai_disclosure = False

    env_publish_naver = os.getenv("PUBLISH_NAVER", "").strip().lower()
    if env_publish_naver in {"1", "true", "yes"}:
        cfg.publish_naver = True
    if env_publish_naver in {"0", "false", "no"}:
        cfg.publish_naver = False

    env_publish_tistory = os.getenv("PUBLISH_TISTORY", "").strip().lower()
    if env_publish_tistory in {"1", "true", "yes"}:
        cfg.publish_tistory = True
    if env_publish_tistory in {"0", "false", "no"}:
        cfg.publish_tistory = False

    env_tistory_blog = os.getenv("TISTORY_DAILY_BLOG_NAME", "").strip()
    if env_tistory_blog:
        cfg.tistory_daily_blog_name = env_tistory_blog

    env_tistory_state = os.getenv("TISTORY_DAILY_STORAGE_STATE_PATH", "").strip()
    if env_tistory_state:
        cfg.tistory_daily_storage_state_path = env_tistory_state

    env_tistory_category = os.getenv("TISTORY_DAILY_CATEGORY", "").strip()
    if env_tistory_category:
        cfg.tistory_daily_category = env_tistory_category

    env_tistory_category_required = os.getenv("TISTORY_DAILY_CATEGORY_REQUIRED", "").strip().lower()
    if env_tistory_category_required in {"1", "true", "yes"}:
        cfg.tistory_daily_category_required = True
    if env_tistory_category_required in {"0", "false", "no"}:
        cfg.tistory_daily_category_required = False

    env_tistory_visibility = os.getenv("TISTORY_DAILY_VISIBILITY", "").strip().lower()
    if env_tistory_visibility in {"public", "protect", "private"}:
        cfg.tistory_daily_visibility = env_tistory_visibility

    env_tistory_headless = os.getenv("TISTORY_DAILY_HEADLESS", "").strip().lower()
    if env_tistory_headless in {"1", "true", "yes"}:
        cfg.tistory_daily_headless = True
    if env_tistory_headless in {"0", "false", "no"}:
        cfg.tistory_daily_headless = False

    env_tistory_root = os.getenv("TISTORY_DAILY_PUBLISHER_ROOT", "").strip()
    if env_tistory_root:
        cfg.tistory_daily_publisher_root = env_tistory_root

    env_tistory_avoid = os.getenv("TISTORY_DAILY_AVOID_SAME_TOPIC", "").strip().lower()
    if env_tistory_avoid in {"1", "true", "yes"}:
        cfg.tistory_daily_avoid_same_topic = True
    if env_tistory_avoid in {"0", "false", "no"}:
        cfg.tistory_daily_avoid_same_topic = False

    cfg.cta_youtube_url = os.getenv("CTA_YOUTUBE_URL", "").strip()
    cfg.cta_template_url = os.getenv("CTA_TEMPLATE_URL", "").strip()
    cfg.cta_contact_url = os.getenv("CTA_CONTACT_URL", "").strip()
    env_category_map = os.getenv("CATEGORY_MAP", "").strip()
    if env_category_map:
        cfg.category_map = env_category_map
    env_outcome_path = os.getenv("POST_OUTCOME_PATH", "").strip()
    if env_outcome_path:
        cfg.post_outcome_path = env_outcome_path
    env_adaptive_window = os.getenv("ADAPTIVE_WINDOW", "").strip()
    if env_adaptive_window.isdigit():
        cfg.adaptive_window = max(20, int(env_adaptive_window))
    env_adaptive_min = os.getenv("ADAPTIVE_MIN_SAMPLES", "").strip()
    if env_adaptive_min.isdigit():
        cfg.adaptive_min_samples = max(3, int(env_adaptive_min))
    env_strength = os.getenv("ADAPTIVE_WEIGHT_STRENGTH", "").strip()
    if env_strength:
        try:
            cfg.adaptive_weight_strength = min(1.5, max(0.0, float(env_strength)))
        except ValueError:
            pass
    return cfg
