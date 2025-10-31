#!/usr/bin/env python3
"""
NASA Gallery Wallpaper Setter
Downloads random images from NASA's image library (spacewalks, astronauts, rockets, etc.)
and sets them as desktop wallpaper
"""

import os
import sys
import json
import urllib.request
import ssl
import random
from datetime import datetime
from pathlib import Path

# Create SSL context that doesn't verify certificates (for older macOS)
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# NASA Images API endpoint
NASA_IMAGES_API = "https://images-api.nasa.gov/search"

# Search keywords - mix of different space imagery types
SEARCH_KEYWORDS = [
    "rocket launch",
    "space shuttle",
    "hubble space telescope",
    "earth from space",
    "mars rover",
    "nebula",
    "galaxy",
    "saturn",
    "jupiter",
    "lunar surface",
    "SpaceX",
    "artemis mission",
    "aurora",
    "comet",
    "solar eclipse"
]

# Directory to store wallpapers
WALLPAPER_DIR = Path.home() / "nasa-wallpaper" / "images"
WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)

# History file to track used images
HISTORY_FILE = Path.home() / "nasa-wallpaper" / "history.json"

def load_history():
    """Load list of recently used NASA IDs"""
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, 'r') as f:
                return json.load(f)
        except:
            return []
    return []

def save_history(history):
    """Save list of recently used NASA IDs (keep last 100)"""
    history = history[-100:]  # Keep only last 100
    with open(HISTORY_FILE, 'w') as f:
        json.dump(history, f)

def search_nasa_images(keyword, media_type="image"):
    """Search NASA's image library for specific keywords"""
    try:
        url = f"{NASA_IMAGES_API}?q={keyword.replace(' ', '%20')}&media_type={media_type}"
        with urllib.request.urlopen(url, context=ssl_context) as response:
            data = json.loads(response.read().decode())
            return data
    except Exception as e:
        print(f"Error searching NASA images: {e}", file=sys.stderr)
        return None

def get_random_image():
    """Get a random high-quality image from NASA's library"""
    # Load history to avoid duplicates
    history = load_history()

    # Pick a random search keyword
    keyword = random.choice(SEARCH_KEYWORDS)
    print(f"Searching for: {keyword}")

    # Search for images
    results = search_nasa_images(keyword)
    if not results or 'collection' not in results:
        return None

    items = results['collection'].get('items', [])
    if not items:
        return None

    # Filter for items with images and exclude recent history
    image_items = []
    for item in items:
        if item.get('data'):
            nasa_id = item['data'][0].get('nasa_id')
            if nasa_id not in history:  # Skip if we've used this recently
                image_items.append(item)

    if not image_items:
        print("All results have been used recently, picking from full results...")
        image_items = [item for item in items if item.get('data')]
        if not image_items:
            return None

    # Pick a random image from more results for variety
    max_results = min(len(image_items), 100)  # Pick from up to 100 results
    selected = random.choice(image_items[:max_results])

    data = selected['data'][0]
    links = selected.get('links', [])

    # Find the image URL
    image_url = None
    for link in links:
        if link.get('render') == 'image':
            image_url = link.get('href')
            break

    if not image_url:
        return None

    # Try to get higher resolution version
    nasa_id = data.get('nasa_id')
    if nasa_id:
        # Get asset manifest for higher res versions
        try:
            asset_url = f"https://images-api.nasa.gov/asset/{nasa_id}"
            with urllib.request.urlopen(asset_url, context=ssl_context) as response:
                asset_data = json.loads(response.read().decode())
                items = asset_data.get('collection', {}).get('items', [])

                # Look for large/original image
                for item in items:
                    href = item.get('href', '')
                    if 'large' in href or 'orig' in href or href.endswith('.jpg') or href.endswith('.png'):
                        image_url = href
                        break
        except:
            pass  # Use the preview URL if we can't get high-res

    return {
        'url': image_url,
        'title': data.get('title', 'NASA Image'),
        'description': data.get('description', ''),
        'date': data.get('date_created', ''),
        'nasa_id': nasa_id,
        'keyword': keyword
    }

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

def set_wallpaper(image_path):
    """Set desktop wallpaper on macOS - tries multiple methods"""

    # Method 1: System Events
    script1 = f'''tell application "System Events" to tell every desktop to set picture to "{image_path}"'''

    # Method 2: Finder
    script2 = f'''tell application "Finder" to set desktop picture to POSIX file "{image_path}"'''

    # Method 3: Direct database modification (newer macOS)
    script3 = f'''
    tell application "System Events"
        set theDesktops to a reference to every desktop
        repeat with x from 1 to (count theDesktops)
            set picture of item x of theDesktops to "{image_path}"
        end repeat
    end tell
    '''

    methods = [
        ("System Events", script1),
        ("Finder", script2),
        ("System Events (loop)", script3)
    ]

    for method_name, script in methods:
        try:
            result = os.system(f"osascript -e '{script}' 2>&1")
            if result == 0:
                print(f"Wallpaper set successfully using {method_name}")
                return True
        except Exception as e:
            print(f"Method {method_name} failed: {e}", file=sys.stderr)
            continue

    # If all methods fail, try opening the image so user can set it manually
    print("All automated methods failed. Opening image for manual setup...", file=sys.stderr)
    os.system(f"open '{image_path}'")
    return False

def main():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Fetching random NASA image...")

    # Get random image
    max_attempts = 5
    image_data = None

    for attempt in range(max_attempts):
        image_data = get_random_image()
        if image_data:
            break
        print(f"Attempt {attempt + 1} failed, retrying...")

    if not image_data:
        print("Could not find suitable image after multiple attempts")
        sys.exit(1)

    print(f"Title: {image_data['title']}")
    print(f"Keyword: {image_data['keyword']}")
    print(f"NASA ID: {image_data['nasa_id']}")
    print(f"URL: {image_data['url']}")

    # Download image
    image_extension = os.path.splitext(image_data['url'])[1] or '.jpg'
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    image_filename = WALLPAPER_DIR / f"nasa_{timestamp}{image_extension}"

    print(f"Downloading to: {image_filename}")
    if not download_image(image_data['url'], image_filename):
        sys.exit(1)

    # Add to history to avoid duplicates
    history = load_history()
    history.append(image_data['nasa_id'])
    save_history(history)

    # Set as wallpaper
    print(f"Setting wallpaper...")
    set_wallpaper(str(image_filename))

    # Always save metadata, even if wallpaper setting had issues
    metadata_file = WALLPAPER_DIR / f"nasa_{timestamp}.json"
    with open(metadata_file, 'w') as f:
        json.dump(image_data, f, indent=2)

    # Open System Preferences to Desktop & Screen Saver
    print("Opening System Preferences...")
    os.system('open -b com.apple.systempreferences /System/Library/PreferencePanes/DesktopScreenEffectsPref.prefPane')

    print("Done!")

if __name__ == "__main__":
    main()
