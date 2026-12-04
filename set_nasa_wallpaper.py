#!/usr/bin/env python3
"""
NASA APOD Wallpaper Setter
Downloads NASA's Astronomy Picture of the Day and sets it as desktop wallpaper
"""

import os
import sys
import json
import urllib.request
import ssl
import random
from datetime import datetime, timedelta
from pathlib import Path

from linux_wallpaper import safe_extension, set_wallpaper

# Verify HTTPS certificates normally.
ssl_context = ssl.create_default_context()

# NASA API key: set NASA_API_KEY in your environment (free at https://api.nasa.gov).
# DEMO_KEY works but is rate limited (30 requests per hour per IP).
NASA_API_KEY = os.environ.get("NASA_API_KEY", "DEMO_KEY")
NASA_APOD_URL = f"https://api.nasa.gov/planetary/apod?api_key={NASA_API_KEY}"

# Directory to store wallpapers
WALLPAPER_DIR = Path.home() / "nasa-wallpaper" / "images"
WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)

# History file to track used dates
HISTORY_FILE = Path.home() / "nasa-wallpaper" / "apod_history.json"

# APOD started on June 16, 1995
APOD_START_DATE = datetime(1995, 6, 16)

def load_history():
    """Load list of used APOD dates"""
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, 'r') as f:
                return json.load(f)
        except:
            return []
    return []

def save_history(history):
    """Save list of used APOD dates (keep last 200)"""
    history = history[-200:]  # Keep only last 200
    with open(HISTORY_FILE, 'w') as f:
        json.dump(history, f)

def get_random_date():
    """Get a random date from APOD history, excluding recently used dates"""
    history = load_history()

    # Calculate total days available
    today = datetime.now()
    total_days = (today - APOD_START_DATE).days

    # Try up to 10 times to find an unused date
    for _ in range(10):
        random_days = random.randint(0, total_days)
        random_date = APOD_START_DATE + timedelta(days=random_days)
        date_str = random_date.strftime('%Y-%m-%d')

        if date_str not in history:
            return date_str

    # If all attempts used, just pick a random date anyway
    random_days = random.randint(0, total_days)
    random_date = APOD_START_DATE + timedelta(days=random_days)
    return random_date.strftime('%Y-%m-%d')

def fetch_nasa_apod(date=None):
    """Fetch Astronomy Picture of the Day from NASA API for a specific date"""
    try:
        url = NASA_APOD_URL
        if date:
            url = f"{NASA_APOD_URL}&date={date}"

        with urllib.request.urlopen(url, context=ssl_context) as response:
            data = json.loads(response.read().decode())
            return data
    except Exception as e:
        print(f"Error fetching APOD data: {e}", file=sys.stderr)
        return None

def download_image(url, filename):
    """Download image from URL to local file"""
    try:
        opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl_context))
        urllib.request.install_opener(opener)
        urllib.request.urlretrieve(url, filename)
        return True
    except Exception as e:
        print(f"Error downloading image: {e}", file=sys.stderr)
        return False


def main():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Fetching random NASA APOD...")

    # Get a random date from APOD history
    random_date = get_random_date()
    print(f"Selected date: {random_date}")

    # Fetch APOD data for that date
    max_attempts = 5
    apod_data = None

    for attempt in range(max_attempts):
        apod_data = fetch_nasa_apod(random_date)
        if apod_data and apod_data.get('media_type') == 'image':
            break
        # If not an image or failed, try another date
        print(f"Attempt {attempt + 1}: Not an image or failed, trying another date...")
        random_date = get_random_date()

    if not apod_data:
        print("Could not find suitable image after multiple attempts")
        sys.exit(1)

    # Get image URL and info
    image_url = apod_data.get('hdurl') or apod_data.get('url')
    title = apod_data.get('title', 'Unknown')
    date = apod_data.get('date', random_date)

    print(f"Title: {title}")
    print(f"Date: {date}")
    print(f"URL: {image_url}")

    # Add date to history
    history = load_history()
    history.append(date)
    save_history(history)

    if image_url.startswith("http://"):
        image_url = "https://" + image_url[len("http://"):]

    # Download image
    image_extension = safe_extension(image_url)
    image_filename = WALLPAPER_DIR / f"nasa_apod_{date}_{datetime.now().strftime('%H%M')}{image_extension}"

    print(f"Downloading to: {image_filename}")
    if not download_image(image_url, image_filename):
        sys.exit(1)

    # Set as wallpaper
    print(f"Setting wallpaper...")
    set_wallpaper(str(image_filename))

    # Save metadata
    metadata_file = WALLPAPER_DIR / f"nasa_apod_{date}_{datetime.now().strftime('%H%M')}.json"
    with open(metadata_file, 'w') as f:
        json.dump(apod_data, f, indent=2)

    print("Done!")

if __name__ == "__main__":
    main()
