#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub Trending 爬虫
爬取每日、每周、每月的trending项目列表并保存为JSON文件
"""

import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime
import time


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
