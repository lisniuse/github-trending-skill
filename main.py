#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, time as dt_time, timedelta
from pathlib import Path

from app_common import load_env_file
from scripts.github_trending_scraper import ScraperConfig, TrendingScraper


PROJECT_ROOT = Path(__file__).resolve().parent
LOG_DIR = PROJECT_ROOT / "logs"
STATE_DIR = PROJECT_ROOT / "state"
RETENTION_DAYS = 30
CHECK_INTERVAL_SECONDS = 30


class DailyLogger:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def log(self, message: str) -> None:
        line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}"
        print(line)
        self._cleanup()
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._directory / f"github-trending-main-{datetime.now().strftime('%Y%m%d')}.log"
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _cleanup(self) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        cutoff = (datetime.now().date() - timedelta(days=RETENTION_DAYS)).strftime("%Y%m%d")
        for path in self._directory.glob("github-trending-main-*.log"):
            suffix = path.stem.rsplit("-", 1)[-1]
            if len(suffix) == 8 and suffix.isdigit() and suffix < cutoff:
                try:
                    path.unlink()
                except OSError:
                    pass


class TrendingWorkerService:
    def __init__(self) -> None:
        load_env_file()
        self.scrape_time = self._parse_scrape_time(os.getenv("SCRAPE_TIME", "21:00"))
        self.logger = DailyLogger(LOG_DIR)
        self.scraper = TrendingScraper(ScraperConfig.from_env())
        self.state_path = STATE_DIR / "main_state.json"
        self.last_run_date = self._load_last_run_date()

    def run_forever(self) -> None:
        self.logger.log(f"GitHub Trending 主进程启动，每日抓取时间 {self.scrape_time.strftime('%H:%M')}")
        while True:
            try:
                now = datetime.now()
                if self._should_run(now):
                    data = self.scraper.run_once(send_notification=True)
                    self.last_run_date = now.strftime("%Y-%m-%d")
                    self._save_last_run_date()
                    self.logger.log(
                        "本轮抓取成功 "
                        f"daily={len(data['data']['daily'])} "
                        f"weekly={len(data['data']['weekly'])} "
                        f"monthly={len(data['data']['monthly'])}"
                    )
            except KeyboardInterrupt:
                self.logger.log("收到退出信号，主进程结束")
                raise
            except Exception as exc:
                self.logger.log(f"本轮抓取失败: {exc}")
            time.sleep(CHECK_INTERVAL_SECONDS)

    def run_testsend(self, use_existing: bool = True) -> None:
        mode = "复用 github_trending.json" if use_existing else "实时抓取"
        self.logger.log(f"开始执行 testsend，模式: {mode}")
        data = self.scraper.run_testsend(use_existing=use_existing)
        self.logger.log(
            "testsend 发送完成 "
            f"daily={len(data['data']['daily'])} "
            f"weekly={len(data['data']['weekly'])} "
            f"monthly={len(data['data']['monthly'])}"
        )

    def _should_run(self, now: datetime) -> bool:
        today = now.strftime("%Y-%m-%d")
        if self.last_run_date == today:
            return False
        return now.time() >= self.scrape_time

    def _load_last_run_date(self) -> str:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        if not self.state_path.exists():
            return ""
        try:
            content = json.loads(self.state_path.read_text(encoding="utf-8"))
            return str(content.get("last_run_date", ""))
        except Exception:
            return ""

    def _save_last_run_date(self) -> None:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps({"last_run_date": self.last_run_date}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _parse_scrape_time(value: str) -> dt_time:
        try:
            return datetime.strptime(value.strip(), "%H:%M").time()
        except ValueError as exc:
            raise ValueError(f"SCRAPE_TIME 配置无效，应为 HH:MM，例如 21:00。当前值: {value}") from exc


def main() -> None:
    service = TrendingWorkerService()
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        if command == "testsend":
            service.run_testsend(use_existing=True)
            return
        if command == "testsend-live":
            service.run_testsend(use_existing=False)
            return
    service.run_forever()


if __name__ == "__main__":
    main()
