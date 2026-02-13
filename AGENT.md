# AGENTS.md

## Project goal
- Raspberry Pi blog assistant: 3 posts/day (08/11/15, random 0~30 min)
- Priority: publish reliability (open_publish_layer -> select_publish_category -> click_final_publish_human)

## Entry points
- 16_blog_start.py: schedule -> wait -> run_blog_pipeline(cfg)
- pipeline.py: attach -> keep_only_one_tab -> enter editor -> topic/style -> generate -> images -> fill -> publish

## Current pain points
- FAIL_no_publish_btn.png / selector & timing issues
- publish layer context (frame vs default_content) unstable
- need failure classification + retries + metrics logging

## Rules
- Do NOT change posting schedule semantics.
- On any UI failure: save screenshot + fail_code + minimal logs.
- Prefer small, reversible changes.

## Done means
- Add failure codes + retries (2-3) for publish step
- reports/stats.csv appended each run
- Provide exact test commands and evidence screenshots
