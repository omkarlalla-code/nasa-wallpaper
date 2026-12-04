# NASA Wallpaper Scripts

Automatically download and set stunning NASA images as your desktop wallpaper (this branch: Linux/sway; `main` is macOS).

## Features

Two different scripts to choose from:

### 1. NASA APOD Wallpaper (`set_nasa_wallpaper.py`)
- Downloads NASA's Astronomy Picture of the Day (APOD)
- Randomly selects from NASA's archive dating back to June 16, 1995
- Tracks history to avoid recent duplicates (last 200 images)
- Automatically sets as desktop wallpaper

### 2. NASA Gallery Wallpaper (`set_nasa_gallery_wallpaper.py`)
- Searches NASA's vast image library for diverse space imagery
- Keywords include: rocket launches, space shuttle, Hubble images, Earth from space, Mars rover, nebulae, galaxies, and more
- Fetches high-resolution versions when available
- Tracks history to avoid recent duplicates (last 100 images)
- Automatically sets as desktop wallpaper

## Requirements

- Python 3.6+
- sway on Linux (uses `swaymsg`); on macOS use the `main` branch
- Internet connection

## Installation

1. Clone this repository:
```bash
git clone https://github.com/YOUR_USERNAME/nasa-wallpaper.git
cd nasa-wallpaper
```

2. Make the scripts executable:
```bash
chmod +x set_nasa_wallpaper.py set_nasa_gallery_wallpaper.py
```

## Usage

### Run Manually

For APOD wallpaper:
```bash
./set_nasa_wallpaper.py
```

For gallery wallpaper:
```bash
./set_nasa_gallery_wallpaper.py
```

### Automated Scheduling with cron

To automatically update your wallpaper daily, add to your crontab:

```bash
# Edit crontab
crontab -e

# Add this line to run APOD wallpaper daily at 9 AM
0 9 * * * cd ~/nasa-wallpaper && ./set_nasa_wallpaper.py >> wallpaper.log 2>&1

# Or run gallery wallpaper every 6 hours
0 */6 * * * cd ~/nasa-wallpaper && ./set_nasa_gallery_wallpaper.py >> wallpaper.log 2>&1
```

### Automated Scheduling with launchd (macOS recommended)

Create a launch agent plist file at `~/Library/LaunchAgents/com.nasa.wallpaper.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.nasa.wallpaper</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>/Users/YOUR_USERNAME/nasa-wallpaper/set_nasa_gallery_wallpaper.py</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>9</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
</dict>
</plist>
```

Load the launch agent:
```bash
launchctl load ~/Library/LaunchAgents/com.nasa.wallpaper.plist
```

## How It Works

1. **Fetches Images**: Connects to NASA APIs to retrieve image data
2. **Downloads**: Saves high-resolution images to `~/nasa-wallpaper/images/`
3. **Sets Wallpaper**: Uses AppleScript to set the image as your desktop background
4. **Tracks History**: Maintains a history file to avoid showing the same images repeatedly
5. **Saves Metadata**: Stores image information and descriptions as JSON files

## Linux (sway) notes

- Wallpaper is applied with `swaymsg output * bg <file> fill` and the latest image is linked at `~/Pictures/wallpapers/current`, which your sway config can point at so it survives restarts.
- Set your own API key: `export NASA_API_KEY=...` (free at https://api.nasa.gov). Without it `DEMO_KEY` is used (rate limited).
- `set_nasa_gallery_wallpaper.py [hubble|jwst|iss|roman] [--dry-run]` only searches those four archives (Hubble, James Webb, ISS on orbit, Nancy Grace Roman Space Telescope), picks one at random if you give no source, and only accepts landscape images of at least 1920x1080. NASA has no resolution filter, so sizes are checked from the first 256 KB of each candidate.
- Every wallpaper is logged in `history.csv` (time, source, NASA ID, title, filename, size, SHA-256, URL). A candidate is rejected if its NASA ID was used before, and a downloaded file is thrown away (logged as `duplicate`) if its SHA-256 matches an older one, which catches the same picture filed under a different ID. On first run the CSV is built from the images already in `images/`.
- HTTPS certificates are verified and only `.jpg`/`.jpeg`/`.png` files are accepted.

## NASA API

The APOD script uses NASA's API with a demo key. For production use, get your own free API key at https://api.nasa.gov

## File Structure

```
nasa-wallpaper/
├── set_nasa_wallpaper.py          # APOD wallpaper script
├── set_nasa_gallery_wallpaper.py  # Gallery wallpaper script
├── images/                         # Downloaded wallpapers (auto-created)
├── apod_history.json              # APOD history (auto-created)
├── history.json                    # Gallery history (auto-created)
└── wallpaper.log                   # Execution logs (auto-created)
```

## Troubleshooting

### Wallpaper Not Setting
- Ensure you have given Python permission to control System Events in macOS System Preferences > Security & Privacy > Privacy > Automation
- Try running the script manually to see any error messages

### SSL Certificate Errors
The scripts include SSL context handling for older macOS versions. If you encounter certificate errors, ensure your system date/time is correct.

### No Images Found
- Check your internet connection
- Verify NASA APIs are accessible (check https://api.nasa.gov and https://images-api.nasa.gov)

## License

MIT License - Feel free to use and modify as needed.

## Credits

- Images provided by NASA's APOD and NASA Image Library
- NASA API: https://api.nasa.gov
