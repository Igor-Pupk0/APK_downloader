# APK Downloader
This script for downloading APK files from Google play store.
---
## How it works
He uses `apkcombo.com` service for downloading APK files and selenium for bypassing cloudflare.

### How to run
First, we need python, FTP server and Firefox.
1) Downloading dependencies:
    `pip install -r requirements.txt`

2) Write into `urls.txt` urls on apps from play store.
3) Write into `config.py` values.
4) Run `main.py`.
5) `link_to_files.txt` contains link to files.
