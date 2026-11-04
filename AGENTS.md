# AGENTS.md

## Commands
- Install: `pip install -r requirements.txt`
- Run scenarios: `python main.py --scenario code|text|merge` (entry: main.py; config via config.py CLI)
- Merge docs tool: `python tools/merge_docs.py <dir> --ext .cs .py --output out.txt`
- Pipeline: `python pipeline.py` → writes `pipeline_output/deepseek_analysis.md`
- Tests: `python -m pytest tests -q` (pytest style)
- Standalone runners: `python tests/test_merge_docs.py`, `python tests/test_safety.py` (unittest-style self-runners, runnable directly)
- New agent tests: `python -m pytest tests/test_agents.py -v`
- Qwen chat task: `python scripts/qwen_task.py --file <task.md> --prompt "..." [--output qwen_answer.md] [--port 9222]`
- Qwen tests: `python -m pytest tests/test_qwen_html_monitor.py tests/test_qwen_dnd_uploader.py tests/test_qwen_client.py -q`

## Structure
- `agent/` — Selenium DeepSeek client (BrowserManager, handlers/, auth, clipboard)
- `detection/` — DOM element finders + selectors (element_finder.py, selectors.py, response_ready.py, action_panel.py)
- `tools/` — инструменты: merge_docs, search (grep_search/glob_search), read_file, write_file, execute, safety, list_dir, edit_file, append_file, delete_file, registry, cli, __main__; регистрируются в tools/registry.py
- `agents/` — pluggable local agents (web_search, page_parser, local_data, qa, browser, merge); BaseAgent in agents/base.py
- `qwen/` — chat.qwen.ai automation (html_monitor.py, dnd_uploader.py, selectors.py, client.py); CLI in scripts/qwen_task.py
- `scripts/`, `tests/`, `docs/`, `prompts/`

## Agent CLI
- `python -m agents --list`
- `python -m agents <name> --query "..."`

## Tools CLI
- `python -m tools --list`
- `python -m tools read_file tools/safety.py` (позиционные аргументы маппятся по сигнатуре)
- `python -m tools grep_search TODO --include "*.py" --max-results 10` (флаги --name value / --name=value / --flag; дефисы → подчёркивания)
- `python -m tools edit_file --path src/x.py --old-text "a" --new-text "b"`
- `python -m tools append_file --path notes.md --content "текст"`
- `python -m tools delete_file --path tmp.txt`

## Conventions
- tests/ prepend repo root to sys.path, then `from tools.X import Y`
- Modules guard heavy imports (network/browser) at module level so import works offline
- Russian docstrings/comments common; English identifiers
- Do NOT rename public APIs despite typos ("LocalAssitent", "merge_docs")
- tools/merge_docs.py excludes `.opencode` and `__pycache__` dirs by default
- Local Ollama optional at http://localhost:11434 — agents must degrade gracefully offline

## Gotchas
- Browser automation requires Edge with remote debugging on port 9222 (config DEBUG_PORT, EDGE_USER_DATA_DIR)
- Auth via DEEPSEEK_EMAIL / DEEPSEEK_PASSWORD env vars (see .env.example)
- Windows: use `python -m pytest` (scripts may not be on PATH)
- Qwen answers: извлекать через футерную кнопку `button[class*='action-control-container-copy']`
  (JS-click + очистка буфера + поллинг). Сырой `.innerText`/`.text` не использовать как основной
  Markdown-ответ. При поломке селекторов — аудит кандидатов и фолбэк innerText (см. README §Известные проблемы Qwen UI).
