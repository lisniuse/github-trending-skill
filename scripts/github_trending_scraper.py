#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub Trending 爬虫
爬取每日、每周、每月的trending项目列表并保存为JSON文件
支持通过 .env 配置大模型翻译 description 字段
"""

import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime
import time
import os

from dotenv import load_dotenv

load_dotenv()

LLM_BASE_URL = os.getenv('LLM_BASE_URL', '').strip()
LLM_MODEL = os.getenv('LLM_MODEL', '').strip()
LLM_TYPE = os.getenv('LLM_TYPE', 'openai').strip().lower()  # 'openai' 或 'anth'
TARGET_LANGUAGE = os.getenv('TARGET_LANGUAGE', '').strip()


def translate_batch(texts):
    """
    批量翻译文本列表到目标语言，返回等长的翻译结果列表。
    空字符串原样返回。
    """
    if not TARGET_LANGUAGE or not LLM_MODEL:
        return texts

    # 过滤掉空字符串，记录索引
    indexed = [(i, t) for i, t in enumerate(texts) if t.strip()]
    if not indexed:
        return texts

    indices, to_translate = zip(*indexed)

    # 构造 prompt
    numbered = '\n'.join(f'{i+1}. {t}' for i, t in enumerate(to_translate))
    prompt = (
        f'Translate the following texts to {TARGET_LANGUAGE}. '
        f'Return ONLY a JSON array of translated strings in the same order, no explanation.\n\n'
        f'{numbered}'
    )

    try:
        if LLM_TYPE == 'anth':
            import anthropic
            kwargs = {'base_url': LLM_BASE_URL} if LLM_BASE_URL else {}
            client = anthropic.Anthropic(api_key=os.getenv('LLM_API_KEY', ''), **kwargs)
            message = client.messages.create(
                model=LLM_MODEL,
                max_tokens=4096,
                messages=[{'role': 'user', 'content': prompt}]
            )
            content = message.content[0].text.strip()
        else:
            from openai import OpenAI
            kwargs = {'base_url': LLM_BASE_URL} if LLM_BASE_URL else {}
            client = OpenAI(api_key=os.getenv('LLM_API_KEY', 'sk-placeholder'), **kwargs)
            response = client.chat.completions.create(
                model=LLM_MODEL,
                messages=[{'role': 'user', 'content': prompt}],
                temperature=0.1,
            )
            content = response.choices[0].message.content.strip()

        # 解析 JSON 数组
        # 兼容模型返回带 markdown 代码块的情况
        if content.startswith('```'):
            content = content.split('```')[1]
            if content.startswith('json'):
                content = content[4:]
        translated = json.loads(content)

        if len(translated) != len(to_translate):
            raise ValueError(f'返回数量不匹配: 期望 {len(to_translate)}, 实际 {len(translated)}')

        result = list(texts)
        for i, idx in enumerate(indices):
            result[idx] = translated[i]
        return result

    except Exception as e:
        print(f'翻译失败，保留原文: {e}')
        return texts


def translate_projects(all_data):
    """翻译所有时间段内项目的 description 字段（去重后批量翻译）"""
    if not TARGET_LANGUAGE or not LLM_MODEL:
        return all_data

    print(f'\n开始翻译 description 到 [{TARGET_LANGUAGE}]，模型: {LLM_MODEL} ({LLM_TYPE})')

    # 收集所有唯一 description
    unique_texts = list({
        p['description']
        for period_data in all_data['data'].values()
        for p in period_data
    })

    print(f'共 {len(unique_texts)} 条唯一 description，批量翻译中...')
    translated_list = translate_batch(unique_texts)
    translation_map = dict(zip(unique_texts, translated_list))

    # 写回各时间段
    for period_data in all_data['data'].values():
        for project in period_data:
            orig = project['description']
            project['description'] = translation_map.get(orig, orig)

    print('翻译完成。')
    return all_data


def scrape_trending(period='daily'):
    """
    爬取指定时间周期的GitHub Trending项目

    Args:
        period: 'daily', 'weekly', 或 'monthly'

    Returns:
        list: 项目信息列表
    """
    url = f'https://github.com/trending?since={period}'
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }

    print(f'正在爬取 {period} trending...')

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
    except requests.RequestException as e:
        print(f'请求失败: {e}')
        return []

    soup = BeautifulSoup(response.text, 'html.parser')
    projects = []

    # 查找所有的repo项目
    repo_list = soup.find_all('article', class_='Box-row')

    for repo in repo_list:
        try:
            # 项目名称和链接
            h2 = repo.find('h2', class_='h3')
            if not h2:
                continue

            link_elem = h2.find('a')
            if not link_elem:
                continue

            repo_name = link_elem.get('href', '').strip('/')
            repo_url = f"https://github.com{link_elem.get('href', '')}"

            # 项目描述
            description_elem = repo.find('p', class_='col-9')
            description = description_elem.text.strip() if description_elem else ''

            # 编程语言
            language_elem = repo.find('span', attrs={'itemprop': 'programmingLanguage'})
            language = language_elem.text.strip() if language_elem else 'Unknown'

            # Stars数量
            stars_elem = repo.find('svg', class_='octicon-star')
            stars = '0'
            if stars_elem:
                stars_parent = stars_elem.find_parent('a')
                if stars_parent:
                    stars = stars_parent.text.strip().replace(',', '')

            # Forks数量
            forks_elem = repo.find('svg', class_='octicon-repo-forked')
            forks = '0'
            if forks_elem:
                forks_parent = forks_elem.find_parent('a')
                if forks_parent:
                    forks = forks_parent.text.strip().replace(',', '')

            # 今日/本周/本月新增stars
            stars_today_elem = repo.find('span', class_='d-inline-block float-sm-right')
            stars_period = '0'
            if stars_today_elem:
                stars_period = stars_today_elem.text.strip().split()[0].replace(',', '')

            project_info = {
                'name': repo_name,
                'url': repo_url,
                'description': description,
                'language': language,
                'stars': stars,
                'forks': forks,
                f'stars_{period}': stars_period
            }

            projects.append(project_info)

        except Exception as e:
            print(f'解析项目信息时出错: {e}')
            continue

    print(f'成功爬取 {len(projects)} 个 {period} trending 项目')
    return projects


def main():
    """主函数"""
    print('=' * 60)
    print('GitHub Trending 爬虫启动')
    print('=' * 60)

    # 爬取三个时间周期的数据
    periods = ['daily', 'weekly', 'monthly']
    all_data = {
        'update_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'data': {}
    }

    for period in periods:
        projects = scrape_trending(period)
        all_data['data'][period] = projects
        # 避免请求过快
        time.sleep(2)

    # 翻译（如果配置了目标语言和模型）
    all_data = translate_projects(all_data)

    # 保存为JSON文件
    output_file = 'github_trending.json'
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        print(f'\n数据已保存到: {output_file}')

        # 打印统计信息
        print('\n统计信息:')
        print(f"  每日trending: {len(all_data['data']['daily'])} 个项目")
        print(f"  每周trending: {len(all_data['data']['weekly'])} 个项目")
        print(f"  每月trending: {len(all_data['data']['monthly'])} 个项目")

    except Exception as e:
        print(f'保存文件失败: {e}')

    print('\n爬取完成!')


if __name__ == '__main__':
    main()
