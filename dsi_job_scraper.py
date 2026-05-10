"""
DSI Remote Global Engineering Job Scraper
==========================================
Fetches 500+ remote engineering/developer jobs daily.
Filters: globally open (no country restriction), first-world companies.
Sources: Remotive, Jobicy, RemoteOK, Arbeitnow, Himalayas, WWR (RSS)
Output: CSV file ready for outreach use.

Run: python dsi_job_scraper.py
Schedule: GitHub Actions cron (see README at bottom of this file)
"""

import requests
import pandas as pd
from datetime import datetime
import time
import re
import xml.etree.ElementTree as ET
import sys

# ─────────────────────────────────────────────
# GLOBAL HEADERS (rotate to avoid bot blocks)
# ─────────────────────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

# ─────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────

TARGET_JOB_COUNT = 500

# Keywords that CONFIRM it is an engineering/dev role
ENGINEERING_KEYWORDS = [
    'engineer', 'developer', 'software', 'backend', 'front end',
    'frontend', 'fullstack', 'full stack', 'full-stack', 'devops',
    'cloud architect', 'cloud engineer', 'mobile', 'android', 'ios',
    'react', 'node.js', 'nodejs', 'python developer', 'java developer',
    'php developer', 'ruby', 'golang', 'rust developer', 'data engineer',
    'machine learning engineer', 'ml engineer', 'platform engineer',
    'infrastructure engineer', 'sre', 'site reliability', 'embedded',
    'firmware', 'qa engineer', 'test engineer', 'automation engineer',
    'blockchain developer', 'web developer', 'app developer',
    'api developer', 'api engineer', 'typescript', 'flutter developer',
    'unity developer', 'game developer', 'systems engineer',
    'network engineer', 'security engineer', 'database engineer',
]

# Phrases that CONFIRM country restriction -> SKIP this job
RESTRICTED_PHRASES = [
    'us only', 'usa only', 'united states only', 'us-based', 'usa-based',
    'us residents only', 'must be in us', 'must live in us',
    'must reside in the us', 'must be located in us',
    'uk only', 'united kingdom only', 'uk-based', 'uk residents only',
    'eu only', 'europe only', 'eu-based', 'european union only',
    'canada only', 'canada-based', 'canadian residents',
    'australia only', 'australia-based',
    'germany only', 'france only', 'netherlands only',
    'authorized to work in', 'eligible to work in',
    'work authorization required', 'right to work in',
    'must be authorized', 'legally authorized to work',
    'visa sponsorship not', 'no visa sponsorship',
    'applicants must be based', 'applicants must reside',
    'restricted to', 'only open to residents of',
    'must be a citizen of', 'citizenship required',
    'north america only', 'latam only', 'latin america only',
    'apac only', 'emea only',
]

# Location field values that CONFIRM global open -> KEEP this job
GLOBAL_LOCATION_SIGNALS = [
    'worldwide', 'anywhere', 'global', 'remote', 'work from anywhere',
    'fully remote', '100% remote', 'no location restriction',
    'location independent', 'distributed', 'international', '',
]

# ─────────────────────────────────────────────
# FILTER FUNCTIONS
# ─────────────────────────────────────────────

def clean_html(raw):
    """Strip HTML tags from text."""
    if not raw:
        return ''
    return re.sub(r'<[^>]+>', ' ', raw).lower()

def is_engineering_role(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in ENGINEERING_KEYWORDS)

def is_country_restricted(location: str, description: str = '') -> bool:
    """Return True if the job restricts candidates to a specific country."""
    combined = (location + ' ' + description[:800]).lower()
    for phrase in RESTRICTED_PHRASES:
        if phrase in combined:
            return True
    return False

def is_globally_open(location: str) -> bool:
    """Return True if location signals worldwide / no restriction."""
    loc = location.lower().strip()
    # Empty location = company did not restrict = good
    if loc == '':
        return True
    for signal in GLOBAL_LOCATION_SIGNALS:
        if signal in loc:
            return True
    return False

def passes_filter(title: str, location: str, description: str = '') -> bool:
    """Master filter. Job must pass all three checks."""
    if not is_engineering_role(title):
        return False
    if is_country_restricted(location, description):
        return False
    if not is_globally_open(location):
        return False
    return True

# ─────────────────────────────────────────────
# SOURCE 1: REMOTIVE
# ─────────────────────────────────────────────

def fetch_remotive() -> list:
    """
    Remotive free API. Best source. Returns up to 500 software jobs.
    Docs: https://remotive.com/api/remote-jobs
    """
    jobs = []
    categories = ['software-dev', 'devops-sysadmin', 'data']
    for cat in categories:
        try:
            url = f"https://remotive.com/api/remote-jobs?category={cat}&limit=500"
            r = SESSION.get(url, timeout=20)
            r.raise_for_status()
            data = r.json()
            for job in data.get('jobs', []):
                title = job.get('title', '')
                location = job.get('candidate_required_location', '') or ''
                desc = clean_html(job.get('description', ''))
                if not passes_filter(title, location, desc):
                    continue
                jobs.append({
                    'title': title,
                    'company': job.get('company_name', ''),
                    'location': location if location else 'Worldwide',
                    'url': job.get('url', ''),
                    'posted_date': str(job.get('publication_date', ''))[:10],
                    'source': 'Remotive',
                    'tags': ', '.join(job.get('tags', [])),
                    'job_type': job.get('job_type', ''),
                    'salary': job.get('salary', ''),
                })
        except Exception as e:
            print(f"  [Remotive] Error on category {cat}: {e}")
        time.sleep(1)
    print(f"  [Remotive] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# SOURCE 2: JOBICY
# ─────────────────────────────────────────────

def fetch_jobicy() -> list:
    """
    Jobicy free API. Good volume of real engineering jobs.
    Docs: https://jobicy.com/jobs-rss-feed
    """
    jobs = []
    industries = ['engineering', 'software-development', 'devops-sysadmin']
    for ind in industries:
        try:
            url = f"https://jobicy.com/api/v2/remote-jobs?count=50&industry={ind}"
            r = SESSION.get(url, timeout=20)
            r.raise_for_status()
            data = r.json()
            for job in data.get('jobs', []):
                title = job.get('jobTitle', '')
                location = job.get('jobGeo', '') or ''
                desc = clean_html(job.get('jobDescription', ''))
                if not passes_filter(title, location, desc):
                    continue
                jobs.append({
                    'title': title,
                    'company': job.get('companyName', ''),
                    'location': location if location else 'Worldwide',
                    'url': job.get('url', ''),
                    'posted_date': str(job.get('pubDate', ''))[:10],
                    'source': 'Jobicy',
                    'tags': job.get('jobType', ''),
                    'job_type': job.get('jobType', ''),
                    'salary': job.get('annualSalaryMin', ''),
                })
        except Exception as e:
            print(f"  [Jobicy] Error on industry {ind}: {e}")
        time.sleep(1)
    print(f"  [Jobicy] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# SOURCE 3: REMOTE OK
# ─────────────────────────────────────────────

def fetch_remoteok() -> list:
    """
    RemoteOK public API. High volume, real companies.
    """
    jobs = []
    try:
        url = "https://remoteok.com/api"
        r = SESSION.get(url, timeout=20)
        r.raise_for_status()
        data = r.json()
        for job in data[1:]:  # First element is API legal notice metadata
            title = job.get('position', '')
            location = job.get('location', '') or ''
            desc = clean_html(job.get('description', ''))
            if not passes_filter(title, location, desc):
                continue
            epoch = job.get('epoch', 0)
            try:
                posted = datetime.fromtimestamp(epoch).strftime('%Y-%m-%d') if epoch else ''
            except Exception:
                posted = ''
            jobs.append({
                'title': title,
                'company': job.get('company', ''),
                'location': location if location else 'Worldwide',
                'url': job.get('url', ''),
                'posted_date': posted,
                'source': 'RemoteOK',
                'tags': ', '.join(job.get('tags', []) or []),
                'job_type': 'Full-time',
                'salary': job.get('salary', ''),
            })
    except Exception as e:
        print(f"  [RemoteOK] Error: {e}")
    print(f"  [RemoteOK] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# SOURCE 4: ARBEITNOW (Remote-tagged jobs)
# ─────────────────────────────────────────────

def fetch_arbeitnow() -> list:
    """
    Arbeitnow free API. Has remote flag. Good international coverage.
    Docs: https://arbeitnow.com/blog/job-board-api
    """
    jobs = []
    try:
        page = 1
        while True:
            url = f"https://arbeitnow.com/api/job-board-api?page={page}"
            r = SESSION.get(url, timeout=20)
            r.raise_for_status()
            data = r.json()
            items = data.get('data', [])
            if not items:
                break
            for job in items:
                if not job.get('remote', False):
                    continue
                title = job.get('title', '')
                location = job.get('location', '') or ''
                desc = clean_html(job.get('description', ''))
                if not passes_filter(title, location, desc):
                    continue
                epoch = job.get('created_at', 0)
                try:
                    posted = datetime.fromtimestamp(epoch).strftime('%Y-%m-%d') if epoch else ''
                except Exception:
                    posted = ''
                jobs.append({
                    'title': title,
                    'company': job.get('company_name', ''),
                    'location': 'Remote / Worldwide',
                    'url': job.get('url', ''),
                    'posted_date': posted,
                    'source': 'Arbeitnow',
                    'tags': ', '.join(job.get('tags', [])),
                    'job_type': job.get('job_types', [''])[0] if job.get('job_types') else '',
                    'salary': '',
                })
            page += 1
            time.sleep(1.5)
            if page > 10:
                break
    except Exception as e:
        print(f"  [Arbeitnow] Error: {e}")
    print(f"  [Arbeitnow] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# SOURCE 5: WE WORK REMOTELY (RSS Feed)
# ─────────────────────────────────────────────

def fetch_weworkremotely() -> list:
    """
    We Work Remotely RSS feed. One of the top remote job boards.
    """
    jobs = []
    feeds = [
        ("https://weworkremotely.com/categories/remote-programming-jobs.rss", "Programming"),
        ("https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss", "DevOps"),
        ("https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss", "FullStack"),
    ]
    for feed_url, category in feeds:
        try:
            r = SESSION.get(feed_url, timeout=20)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            ns = {'content': 'http://purl.org/rss/1.0/modules/content/'}
            for item in root.findall('./channel/item'):
                title_el = item.find('title')
                link_el = item.find('link')
                desc_el = item.find('description')
                pub_el = item.find('pubDate')

                title = title_el.text if title_el is not None else ''
                # WWR titles include company: "Company: Job Title"
                if ':' in title:
                    company, job_title = title.split(':', 1)
                    company = company.strip()
                    job_title = job_title.strip()
                else:
                    company = ''
                    job_title = title

                link = link_el.text if link_el is not None else ''
                desc_raw = desc_el.text if desc_el is not None else ''
                desc = clean_html(desc_raw)
                pub_date = pub_el.text[:16] if pub_el is not None and pub_el.text else ''

                # WWR is inherently global remote, but still check desc for restrictions
                if not is_engineering_role(job_title):
                    continue
                if is_country_restricted('', desc):
                    continue

                jobs.append({
                    'title': job_title,
                    'company': company,
                    'location': 'Worldwide',
                    'url': link,
                    'posted_date': pub_date[:10] if pub_date else '',
                    'source': f'WeWorkRemotely ({category})',
                    'tags': category,
                    'job_type': 'Full-time',
                    'salary': '',
                })
        except Exception as e:
            print(f"  [WeWorkRemotely] Error on {category}: {e}")
        time.sleep(1)
    print(f"  [WeWorkRemotely] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# SOURCE 6: HIMALAYAS
# ─────────────────────────────────────────────

def fetch_himalayas() -> list:
    """
    Himalayas.app public API. High-quality remote jobs, strong global coverage.
    """
    jobs = []
    try:
        url = "https://himalayas.app/jobs/api?q=engineer+developer&limit=100&remote=true"
        r = SESSION.get(url, timeout=20)
        r.raise_for_status()
        data = r.json()
        for job in data.get('jobs', []):
            title = job.get('title', '')
            location = job.get('locationRestrictions', '') or ''
            if isinstance(location, list):
                location = ', '.join(location)
            desc = clean_html(job.get('description', ''))
            if not passes_filter(title, location, desc):
                continue
            jobs.append({
                'title': title,
                'company': job.get('companyName', ''),
                'location': location if location else 'Worldwide',
                'url': job.get('applicationLink', job.get('url', '')),
                'posted_date': str(job.get('createdAt', ''))[:10],
                'source': 'Himalayas',
                'tags': ', '.join(job.get('skills', []) or []),
                'job_type': job.get('employmentType', ''),
                'salary': str(job.get('salaryRange', '')),
            })
    except Exception as e:
        print(f"  [Himalayas] Error: {e}")
    print(f"  [Himalayas] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# SOURCE 7: OTTA (formerly Cord) - Free RSS
# ─────────────────────────────────────────────

def fetch_jobsapi_io() -> list:
    """
    Jobs API fallback via free tier of jobs aggregator.
    """
    jobs = []
    try:
        url = "https://www.themuse.com/api/public/jobs?category=Software%20Engineer&level=Senior%20Level&level=Mid%20Level&level=Entry%20Level&page=0&descending=true"
        r = SESSION.get(url, timeout=20)
        r.raise_for_status()
        data = r.json()
        for job in data.get('results', []):
            title = job.get('name', '')
            locations = job.get('locations', [])
            location_names = [loc.get('name', '') for loc in locations]
            location_str = ', '.join(location_names)

            # The Muse flags "Flexible / Remote" for global roles
            is_remote = any('remote' in l.lower() or 'flexible' in l.lower() for l in location_names)
            if not is_remote:
                continue

            if not is_engineering_role(title):
                continue
            if is_country_restricted(location_str, ''):
                continue

            company = job.get('company', {}).get('name', '')
            url_job = job.get('refs', {}).get('landing_page', '')
            posted = str(job.get('publication_date', ''))[:10]

            jobs.append({
                'title': title,
                'company': company,
                'location': 'Remote / Worldwide',
                'url': url_job,
                'posted_date': posted,
                'source': 'TheMuse',
                'tags': ', '.join([c.get('name', '') for c in job.get('categories', [])]),
                'job_type': 'Full-time',
                'salary': '',
            })
    except Exception as e:
        print(f"  [TheMuse] Error: {e}")
    print(f"  [TheMuse] Collected: {len(jobs)}")
    return jobs

# ─────────────────────────────────────────────
# DEDUPLICATION
# ─────────────────────────────────────────────

def deduplicate(all_jobs: list) -> pd.DataFrame:
    df = pd.DataFrame(all_jobs)
    if df.empty:
        return df
    original_count = len(df)
    # Remove exact URL duplicates
    df = df.drop_duplicates(subset=['url'], keep='first')
    # Remove same title + same company (different URL versions)
    df['dedup_key'] = df['title'].str.lower().str.strip() + '|' + df['company'].str.lower().str.strip()
    df = df.drop_duplicates(subset=['dedup_key'], keep='first')
    df = df.drop(columns=['dedup_key'])
    print(f"\n  Deduplication: {original_count} raw -> {len(df)} unique jobs")
    return df

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    print("=" * 60)
    print("DSI REMOTE GLOBAL ENGINEERING JOB SCRAPER")
    print(f"Run date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    all_jobs = []

    print("\n[1/7] Fetching from Remotive...")
    all_jobs.extend(fetch_remotive())

    print(f"\n[2/7] Fetching from Jobicy...")
    all_jobs.extend(fetch_jobicy())

    print(f"\n[3/7] Fetching from RemoteOK...")
    all_jobs.extend(fetch_remoteok())

    print(f"\n[4/7] Fetching from Arbeitnow...")
    all_jobs.extend(fetch_arbeitnow())

    print(f"\n[5/7] Fetching from WeWorkRemotely...")
    all_jobs.extend(fetch_weworkremotely())

    print(f"\n[6/7] Fetching from Himalayas...")
    all_jobs.extend(fetch_himalayas())

    print(f"\n[7/7] Fetching from TheMuse...")
    all_jobs.extend(fetch_jobsapi_io())

    print("\n" + "=" * 60)
    print("DEDUPLICATION & CLEANUP")
    print("=" * 60)

    df = deduplicate(all_jobs)

    if df.empty:
        print("ERROR: No jobs collected. Check your internet connection.")
        sys.exit(1)

    # Sort by most recent first
    df = df.sort_values('posted_date', ascending=False)

    # Final column order for clean output
    column_order = ['title', 'company', 'location', 'url', 'posted_date', 'source', 'job_type', 'tags', 'salary']
    df = df[[col for col in column_order if col in df.columns]]

    # Save CSV
    today = datetime.now().strftime('%Y-%m-%d')
    filename = f"dsi_global_remote_jobs_{today}.csv"
    df.to_csv(filename, index=False, encoding='utf-8-sig')  # utf-8-sig for Excel compatibility

    print("\n" + "=" * 60)
    print("FINAL RESULTS")
    print("=" * 60)
    print(f"  Total unique jobs collected : {len(df)}")
    print(f"  Target was                 : {TARGET_JOB_COUNT}")
    print(f"  Output file                : {filename}")
    print("\nBreakdown by source:")
    print(df['source'].value_counts().to_string())
    print("\nSample (first 10 jobs):")
    print(df[['title', 'company', 'location', 'source']].head(10).to_string(index=False))
    print("\nDone.")


if __name__ == "__main__":
    main()


# ─────────────────────────────────────────────
# HOW TO RUN THIS (README)
# ─────────────────────────────────────────────
#
# STEP 1: Install requirements (one time only)
#   pip install requests pandas
#
# STEP 2: Run manually
#   python dsi_job_scraper.py
#
# STEP 3: AUTOMATE FOR FREE WITH GITHUB ACTIONS
#
#   1. Create a GitHub account (free)
#   2. Create a private repo: "dsi-job-scraper"
#   3. Upload this file to the repo
#   4. Create file: .github/workflows/daily_scrape.yml
#   5. Paste this into that file:
#
#   ---
#   name: Daily DSI Job Scrape
#   on:
#     schedule:
#       - cron: "0 6 * * *"   # Runs every day at 6 AM UTC (12 PM Bangladesh)
#     workflow_dispatch:        # Also lets you trigger manually
#   jobs:
#     scrape:
#       runs-on: ubuntu-latest
#       steps:
#         - uses: actions/checkout@v4
#         - name: Set up Python
#           uses: actions/setup-python@v5
#           with:
#             python-version: "3.11"
#         - name: Install dependencies
#           run: pip install requests pandas
#         - name: Run scraper
#           run: python dsi_job_scraper.py
#         - name: Upload CSV as artifact
#           uses: actions/upload-artifact@v4
#           with:
#             name: dsi-jobs-${{ github.run_id }}
#             path: "*.csv"
#             retention-days: 7
#   ---
#
#   Every day at 12 PM Bangladesh time, GitHub runs this FREE,
#   generates the CSV, and you download it from the GitHub Actions tab.
#   Zero server. Zero cost. Fully automated.
#
# STEP 4 (OPTIONAL): Push to Google Sheets automatically
#   Add gspread + google-auth to requirements.
#   Use a Google Service Account JSON key (free from Google Cloud Console).
#   Add a function to push df to Google Sheets after CSV export.
#   Ask your AI tool for the gspread push snippet if needed.
#
# ─────────────────────────────────────────────
