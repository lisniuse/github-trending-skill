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
- `SKILL.md`: The skill definition file used by Claude.
- `requirements.txt`: Python dependencies.
- `github_trending.json`: The output data file (generated).
