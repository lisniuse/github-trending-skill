# GitHub Trending Skill

This is a Claude Skill designed to scrape GitHub Trending repositories. It allows users to fetch popular projects across different time periods (daily, weekly, monthly) and save the structured data for analysis.

## Features

- **Multi-period Scraping**: Fetches trending repositories for daily, weekly, and monthly periods.
- **Rich Metadata**: Extracts repository name, URL, description, primary language, total stars, forks, and period-specific star gains.
- **Structured Output**: Saves all data into a single, well-structured `github_trending.json` file.
- **Update Timestamp**: Includes the time of the last scrape in the output file.

## Installation

1.  **Clone the repository** (if applicable) or ensure you have the files locally.
2.  **Install Dependencies**:
    The project requires Python and the following packages:
    - `requests`
    - `beautifulsoup4`

    Install them using `pip`:

    ```bash
    pip install -r requirements.txt
    ```

## Usage

### As a Standalone Script

You can run the scraper directly from the command line:

```bash
python scripts/github_trending_scraper.py
```

This will:
1.  Scrape GitHub Trending pages for all configured periods.
2.  Print progress and statistics to the console.
3.  Generate or overwrite `github_trending.json` in the project root.

### As a Long-Running Main Process

The project now also provides a long-running entrypoint:

```bash
python main.py
```

This main process will:
1.  Load configuration from `.env`
2.  Scrape GitHub Trending once per day based on `SCRAPE_TIME`
3.  Save the latest result into `github_trending.json`
4.  Send a Feishu notification through `picoclaw` when the trending list changes

Example:

```env
SCRAPE_TIME=21:00
```

This means the main process will run once every day at 21:00.
If the ranking changed, the scheduled notification uses the same full-list format as `testsend`.

For slow network environments, you can also tune the GitHub request behavior:

```env
GITHUB_CONNECT_TIMEOUT_SECONDS=10
GITHUB_READ_TIMEOUT_SECONDS=45
GITHUB_REQUEST_RETRIES=3
HTTP_PROXY=127.0.0.1:2334
HTTPS_PROXY=127.0.0.1:2334
```

Proxy values can be written either as `127.0.0.1:2334` or with scheme like `http://127.0.0.1:2334`.

To force a real scrape and send the current result to the configured channel immediately:

```bash
python main.py testsend
```

This command reuses the current `github_trending.json` and sends the full daily/weekly/monthly lists in a single message.

If you want to force a fresh live scrape before sending:

```bash
python main.py testsend-live
```

### Deploy Source

```bash
python deploy.py
```

This will upload the project source to `/home/nuonuo/app/github-trending-skill`, excluding `.env`, `state/`, `logs/`, `.git/`, `__pycache__/`, and `.venv/`.

### As a Claude Skill

This repository is structured as a Claude Skill.
- **Skill Definition**: [SKILL.md](SKILL.md) contains the skill metadata and instructions for Claude.
- **Invocation**: Claude will use this skill when you ask for "GitHub trending", "popular repos", etc.

## Output Format

The `github_trending.json` file has the following structure:

```json
{
  "update_time": "YYYY-MM-DD HH:MM:SS",
  "data": {
    "daily": [
      {
        "name": "owner/repo",
        "url": "https://github.com/owner/repo",
        "description": "Project description...",
        "language": "Python",
        "stars": "10,500",
        "forks": "1,200",
        "stars_today": "150 stars today"
      },
      ...
    ],
    "weekly": [...],
    "monthly": [...]
  }
}
```

## File Structure

- `scripts/github_trending_scraper.py`: The core Python script logic.
- `main.py`: Long-running main process for periodic scraping and notifications.
- `state/main_state.json`: Stores the last successful run date to avoid duplicate runs on restart.
- `app_common.py`: Shared `.env` loading and notification helper.
- `SKILL.md`: The skill definition file used by Claude.
- `requirements.txt`: Python dependencies.
- `github_trending.json`: The output data file (generated).
