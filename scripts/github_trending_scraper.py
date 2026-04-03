#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app_common import NotificationClient, load_env_file


PERIODS = ("daily", "weekly", "monthly")
PERIOD_TITLES = {"daily": "日榜", "weekly": "周榜", "monthly": "月榜"}
OUTPUT_FILE = PROJECT_ROOT / "github_trending.json"


@dataclass(frozen=True)
class ScraperConfig:
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    llm_type: str
    target_language: str
    picoclaw_exe: str
    picoclaw_channel: str
    request_connect_timeout: int
    request_read_timeout: int
    request_retries: int
    llm_timeout_seconds: int
    translation_batch_size: int

    @classmethod
    def from_env(cls) -> "ScraperConfig":
        load_env_file()
        return cls(
            llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
            llm_base_url=os.getenv("LLM_BASE_URL", "").strip(),
            llm_model=os.getenv("LLM_MODEL", "").strip(),
            llm_type=os.getenv("LLM_TYPE", "openai").strip().lower(),
            target_language=os.getenv("TARGET_LANGUAGE", "").strip(),
            picoclaw_exe=os.getenv("PICOCLAW_EXE", "").strip(),
            picoclaw_channel=os.getenv("PICOCLAW_CHANNEL", "feishu").strip() or "feishu",
            request_connect_timeout=int(os.getenv("GITHUB_CONNECT_TIMEOUT_SECONDS", "10")),
            request_read_timeout=int(os.getenv("GITHUB_READ_TIMEOUT_SECONDS", "45")),
            request_retries=int(os.getenv("GITHUB_REQUEST_RETRIES", "3")),
            llm_timeout_seconds=max(30, int(os.getenv("LLM_TIMEOUT_SECONDS", "600"))),
            translation_batch_size=max(1, int(os.getenv("TRANSLATION_BATCH_SIZE", "4"))),
        )


class TrendingScraper:
    def __init__(self, config: ScraperConfig) -> None:
        self.config = config
        self.notification = NotificationClient(config.picoclaw_exe, config.picoclaw_channel)
        self.session = self._build_session()

    def run_once(self, send_notification: bool = False) -> dict[str, Any]:
        previous_data = self.load_existing_data()
        current_data = self.scrape_all_periods()
        self.save_data(current_data)
        if send_notification and self.has_data_changes(previous_data, current_data):
            self.send_message(self.build_full_list_message(current_data))
        return current_data

    def run_testsend(self, use_existing: bool = True) -> dict[str, Any]:
        if use_existing:
            current_data = self.load_existing_data()
            if not current_data:
                raise RuntimeError("未找到 github_trending.json，无法复用本地数据发送。先执行一次抓取或使用 testsend-live。")
            print(f"复用现有数据发送: {OUTPUT_FILE}")
        else:
            current_data = self.scrape_all_periods()
            self.save_data(current_data)
        self.send_message(self.build_full_list_message(current_data))
        return current_data

    def scrape_all_periods(self) -> dict[str, Any]:
        all_data = {"update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "data": {}}
        for period in PERIODS:
            projects = self.scrape_period(period)
            if not projects:
                raise RuntimeError(f"{period} trending 抓取失败，结果为空")
            all_data["data"][period] = projects
            time.sleep(2)
        return self.translate_projects(all_data)

    def scrape_period(self, period: str) -> list[dict[str, str]]:
        url = f"https://github.com/trending?since={period}"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        }
        print(
            f"正在抓取 {period} trending... "
            f"(connect={self.config.request_connect_timeout}s, "
            f"read={self.config.request_read_timeout}s, "
            f"retries={self.config.request_retries})"
        )
        response = self.session.get(
            url,
            headers=headers,
            timeout=(self.config.request_connect_timeout, self.config.request_read_timeout),
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        projects: list[dict[str, str]] = []
        for repo in soup.find_all("article", class_="Box-row"):
            try:
                project = self._parse_repo(repo, period)
                if project:
                    projects.append(project)
            except Exception as exc:
                print(f"解析 {period} 项目失败: {exc}")
        print(f"成功抓取 {len(projects)} 个 {period} trending 项目")
        return projects

    def translate_projects(self, all_data: dict[str, Any]) -> dict[str, Any]:
        if not self.config.target_language or not self.config.llm_model or not self.config.llm_api_key:
            return all_data
        print(f"开始翻译 description 到 [{self.config.target_language}]，模型: {self.config.llm_model}")
        unique_texts = list(
            {
                project["description"]
                for period_projects in all_data["data"].values()
                for project in period_projects
                if project["description"].strip()
            }
        )
        if not unique_texts:
            return all_data

        translated: list[str] = []
        for start in range(0, len(unique_texts), self.config.translation_batch_size):
            batch = unique_texts[start : start + self.config.translation_batch_size]
            print(
                f"翻译批次 {start // self.config.translation_batch_size + 1} "
                f"({len(batch)} 条)"
            )
            translated.extend(self.translate_batch(batch))

        translation_map = dict(zip(unique_texts, translated))
        for period_projects in all_data["data"].values():
            for project in period_projects:
                text = project["description"]
                if text:
                    project["description"] = translation_map.get(text, text)
        return all_data

    def translate_batch(self, texts: list[str]) -> list[str]:
        numbered = "\n".join(f"{i + 1}. {text}" for i, text in enumerate(texts))
        prompt = (
            f"Translate the following texts to {self.config.target_language}. "
            "Return ONLY a JSON array of translated strings in the same order, no explanation.\n\n"
            f"{numbered}"
        )
        try:
            if self.config.llm_type == "anth":
                import anthropic

                kwargs = {"base_url": self.config.llm_base_url} if self.config.llm_base_url else {}
                client = anthropic.Anthropic(api_key=self.config.llm_api_key, **kwargs)
                message = client.messages.create(
                    model=self.config.llm_model,
                    max_tokens=4096,
                    messages=[{"role": "user", "content": prompt}],
                )
                content = message.content[0].text.strip()
            else:
                headers = {
                    "Authorization": f"Bearer {self.config.llm_api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": self.config.llm_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                }
                session = requests.Session()
                session.trust_env = False
                response = session.post(
                    f"{self.config.llm_base_url.rstrip('/')}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=self.config.llm_timeout_seconds,
                )
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"].strip()
            translated = json.loads(self._strip_markdown_code_fence(content))
            if len(translated) != len(texts):
                raise ValueError(f"翻译返回数量不匹配: 期望 {len(texts)}，实际 {len(translated)}")
            return translated
        except Exception as exc:
            print(f"翻译失败，保留原文: {exc}")
            if len(texts) == 1:
                return texts
            mid = len(texts) // 2
            return self.translate_batch(texts[:mid]) + self.translate_batch(texts[mid:])

    @staticmethod
    def load_existing_data() -> dict[str, Any] | None:
        if not OUTPUT_FILE.exists():
            return None
        try:
            return json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        except Exception:
            return None

    @staticmethod
    def save_data(data: dict[str, Any]) -> None:
        OUTPUT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"数据已保存到: {OUTPUT_FILE}")

    @staticmethod
    def has_data_changes(previous: dict[str, Any] | None, current: dict[str, Any]) -> bool:
        if not previous or "data" not in previous:
            return True
        for period in PERIODS:
            old_names = [item["name"] for item in previous.get("data", {}).get(period, [])]
            new_names = [item["name"] for item in current.get("data", {}).get(period, [])]
            if old_names != new_names:
                return True
        return False

    def build_full_list_message(self, current: dict[str, Any]) -> str:
        lines: list[str] = []
        for index, period in enumerate(PERIODS):
            items = current.get("data", {}).get(period, [])
            if index > 0:
                lines.extend(["", ""])
            lines.append(f"{PERIOD_TITLES.get(period, period)} | {len(items)} 个")
            for idx, item in enumerate(items, start=1):
                lines.append(self._format_project_line(idx, item))
        return "\n".join(lines)

    def send_message(self, message: str) -> None:
        if not self.notification.enabled:
            raise RuntimeError("未配置通知通道")
        if self.notification.send(message):
            print("通知已发送。")
            return
        raise RuntimeError(f"通知发送失败: {self.notification.last_error}")

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=self.config.request_retries,
            read=self.config.request_retries,
            connect=self.config.request_retries,
            backoff_factor=1,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    @staticmethod
    def _format_project_line(index: int, item: dict[str, Any]) -> str:
        description = " ".join(str(item.get("description", "")).split())
        if description:
            return f"{index}. {description} —— {item['name']}"
        return f"{index}. {item['name']}"

    @staticmethod
    def _parse_repo(repo: Any, period: str) -> dict[str, str] | None:
        h2 = repo.find("h2", class_="h3")
        if not h2:
            return None
        link_elem = h2.find("a")
        if not link_elem:
            return None
        repo_name = link_elem.get("href", "").strip("/")
        repo_url = f"https://github.com{link_elem.get('href', '')}"
        description_elem = repo.find("p", class_="col-9")
        description = description_elem.text.strip() if description_elem else ""
        language_elem = repo.find("span", attrs={"itemprop": "programmingLanguage"})
        language = language_elem.text.strip() if language_elem else "Unknown"
        stars = TrendingScraper._extract_metric(repo, "octicon-star")
        forks = TrendingScraper._extract_metric(repo, "octicon-repo-forked")
        stars_period = "0"
        stars_period_elem = repo.find("span", class_="d-inline-block float-sm-right")
        if stars_period_elem:
            stars_period = stars_period_elem.text.strip().split()[0].replace(",", "")
        return {
            "name": repo_name,
            "url": repo_url,
            "description": description,
            "language": language,
            "stars": stars,
            "forks": forks,
            f"stars_{period}": stars_period,
        }

    @staticmethod
    def _extract_metric(repo: Any, icon_class: str) -> str:
        icon = repo.find("svg", class_=icon_class)
        if not icon:
            return "0"
        parent = icon.find_parent("a")
        return parent.text.strip().replace(",", "") if parent else "0"

    @staticmethod
    def _strip_markdown_code_fence(content: str) -> str:
        if not content.startswith("```"):
            return content
        parts = content.split("```")
        if len(parts) < 2:
            return content
        body = parts[1]
        return body[4:] if body.startswith("json") else body


def main() -> None:
    print("=" * 60)
    print("GitHub Trending 抓取启动")
    print("=" * 60)
    scraper = TrendingScraper(ScraperConfig.from_env())
    data = scraper.run_once(send_notification=False)
    print(f"daily: {len(data['data']['daily'])} 个项目")
    print(f"weekly: {len(data['data']['weekly'])} 个项目")
    print(f"monthly: {len(data['data']['monthly'])} 个项目")
    print("抓取完成")


if __name__ == "__main__":
    main()
