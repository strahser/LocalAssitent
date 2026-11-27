# -*- coding: utf-8 -*-
"""Send a task file prompt to DeepSeek Chat via LocalAssitent DeepSeekClient.

Usage:
    python scripts\deepseek_send_task.py --file <task.txt>
Task file: first line = output path, rest = full prompt.
Saves the full answer to output path, verifies marker. Does NOT close the browser.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logger import Logger
from pipeline import build_client

MARKER = "КОНЕЦ_ТЗ"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True, help="task file (first line = output path)")
    args = ap.parse_args()

    with open(args.file, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    output_path = lines[0].strip()
    prompt = "\n".join(lines[1:]).strip()

    print("=" * 60)
    print("  DEEPSEEK: sending prompt to chat.deepseek.com")
    print("=" * 60)
    print(f"[1/3] prompt chars: {len(prompt)}")
    print(f"[1/3] output: {output_path}")

    logger = Logger(
        log_to_html=False,
        log_to_file=True,
        save_responses=True,
        log_file=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deepseek_task.log"),
        html_file=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deepseek_task_log.html"),
    )

    client = build_client(logger, "deepseek", email="", password="", model=None, timeout=600)

    print("[2/3] sending...")
    start = time.time()
    result = client.send_prompt_with_code(prompt)
    elapsed = time.time() - start
    print(f"[2/3] answer received in {elapsed:.1f} s")

    if result is None:
        print("[!] NO ANSWER from DeepSeek")
        logger.log("DeepSeek: no answer", "ERROR")
        sys.exit(2)

    full_text, code_text = result

    print(f"[3/3] saving answer ({len(full_text)} chars)...")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(full_text)

    has_marker = MARKER in full_text
    print(f"      marker '{MARKER}': {has_marker}")
    print(f"      saved: {output_path}")
    print("      last 120 chars:", repr(full_text[-120:]))
    if not has_marker:
        print("[!] WARNING: marker NOT found - answer may be truncated")
        sys.exit(3)
    print("DONE")
    sys.exit(0)

if __name__ == "__main__":
    main()
