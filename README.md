# BFSI Data Crawler 🇻🇳

A Python crawler for **Banking, Financial Services & Insurance (BFSI)** news and intelligence from 28 Vietnamese and international sources.

## Sources

| Group | Sources |
|---|---|
| **BFSI Native** | CafeF, VietnamFinance, Vietstock, NDH, Tin Nhanh Chứng Khoán, Đầu Tư Chứng Khoán |
| **Banking / Niche** | VNBA, VietnamCredit, VietnamBiz, Tạp Chí Ngân Hàng, Thời Báo Ngân Hàng |
| **Research** | VnDirect Research, SSI Research, FPTS Research |
| **Economy Media** | VnEconomy, Vietnam Investment Review, VietnamNet, Tuổi Trẻ, Thanh Niên |
| **General BFSI** | VnExpress Business, Vietnam News, Dân Trí |
| **International** | Vietnam Briefing, Asian Banking & Finance, World Bank Vietnam |
| **Niche Intelligence** | FiinGroup, Vietcap, Dragon Capital |

## Setup

```bash
# 1. Clone
git clone https://github.com/sophie-nguyenthuthuy/bfsi-data-crawler.git
cd bfsi-data-crawler

# 2. Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

## Usage

### List all configured sources

```bash
python main.py sources

# Filter by group
python main.py sources --group bfsi_native

# Filter by crawler type
python main.py sources --type rss
```

### Run the crawler

```bash
# Crawl all 28 sources
python main.py run

# Crawl specific sources
python main.py run -s cafef -s vneconomy

# Crawl an entire group
python main.py run --group bfsi_native

# Crawl by tier (1 = top-tier, 2 = mid, 3 = niche)
python main.py run --tier 1

# English-language sources only
python main.py run --language en

# Also fetch full article text (slower, more requests)
python main.py run --fetch-content

# Dry-run (crawl but don't save to DB)
python main.py run --no-save

# Adjust request delay (default 1.2s)
python main.py run --delay 2.0

# Verbose / debug logging
python main.py -v run -s cafef
```

### Export data

```bash
# Export all articles to JSON
python main.py export --format json

# Export to CSV
python main.py export --format csv

# Filter before exporting
python main.py export --format json --source vneconomy
python main.py export --format csv --topic banking
python main.py export --format json --group bfsi_native --language vi

# Custom output filename
python main.py export --format json -o my_export.json
```

Exports are saved to the `output/` directory.

### View statistics

```bash
python main.py stats
```

## Data Model

Each article is stored with the following fields:

| Field | Description |
|---|---|
| `id` | SHA-256 hash of URL (24 chars, used for deduplication) |
| `url` | Article URL |
| `title` | Headline |
| `source_id` | Source key (e.g. `cafef`) |
| `source_name` | Display name (e.g. `CafeF`) |
| `group` | Source group (e.g. `bfsi_native`) |
| `topic` | Feed topic (e.g. `banking`, `securities`) |
| `language` | `vi` or `en` |
| `description` | Article summary / lead paragraph |
| `content` | Full body text (only when `--fetch-content` is used) |
| `image_url` | Featured image URL |
| `published_at` | Publication timestamp (ISO 8601, UTC) |
| `crawled_at` | Crawl timestamp (ISO 8601, UTC) |

Data is stored in `data/bfsi.db` (SQLite) and can be exported to JSON or CSV.

## Adding or Editing Sources

All source configuration lives in `config/sources.yaml`.

**RSS source example:**
```yaml
- id: my_source
  name: "My Source"
  url: "https://example.com"
  tier: 1
  group: bfsi_native
  language: vi
  type: rss
  feeds:
    - url: "https://example.com/banking.rss"
      topic: banking
    - url: "https://example.com/securities.rss"
      topic: securities
```

**HTML source example:**
```yaml
- id: my_source
  name: "My Source"
  url: "https://example.com"
  tier: 2
  group: economy_media
  language: vi
  type: html
  listing_url: "https://example.com/finance-news"
  selectors:
    article_links: ".news-item a, h3 a"
    title: "h1.article-title"
    description: ".sapo, .lead"
    content: ".article-content"
    date: "time, .post-date"
    image: ".featured-img img"
  extra_listings:
    - url: "https://example.com/banking"
      topic: banking
```

## Project Structure

```
bfsi-data-crawler/
├── config/
│   └── sources.yaml        # Source definitions (RSS feeds + HTML selectors)
├── src/
│   ├── models.py           # Article dataclass
│   ├── storage.py          # SQLite storage + JSON/CSV export
│   ├── session.py          # Rate-limited HTTP session with retry
│   ├── rss_crawler.py      # Generic RSS crawler (feedparser)
│   ├── html_crawler.py     # Generic HTML scraper (BeautifulSoup)
│   └── crawler_manager.py  # Orchestrator
├── data/                   # SQLite database (gitignored)
├── output/                 # JSON / CSV exports (gitignored)
├── main.py                 # CLI entry point
└── requirements.txt
```
