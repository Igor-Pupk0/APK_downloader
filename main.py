import re
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.firefox.options import Options
from config import *
import ftplib
import logging
from datetime import datetime
import os
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s]: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)

TARGET_SPEED_MBPS = 1.0
CHUNK_SIZE_BYTES = 1024 * 512

REQUIRED_TIME_PER_CHUNK = (CHUNK_SIZE_BYTES / (1024 * 1024)) / TARGET_SPEED_MBPS

def throttle_callback(chunk):
    time.sleep(10)



def upload_file_to_ftp(filename, filepath):

    AVG_SPEED_MBPS = 5.0
    MIN_TIMEOUT = 15
    MAX_TIMEOUT = 180 

    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
    calculated_timeout = max(MIN_TIMEOUT, min(file_size_mb / AVG_SPEED_MBPS, MAX_TIMEOUT))


    today = datetime.now()
    year = str(today.year)
    month = str(today.month).zfill(2)
    day = str(today.day).zfill(2)

    
    
    ftp_connection = ftplib.FTP()
    try:
        ftp_connection.connect(FTP_SERVER_DOMAIN, FTP_SERVER_PORT, timeout=calculated_timeout)
        ftp_connection.login(user=FTP_USERNAME, passwd=FTP_PASSWORD)
    except:
        logging.error("Can`t connect to FTP server, wait timeout...")
        time.sleep(TIMEOUT)
        
        return upload_file_to_ftp(filename, filepath)
    
    
    try:
        folder_name = FTP_FOLDER_FOR_APKS.lstrip('/')

        if folder_name not in ftp_connection.nlst():
            ftp_connection.mkd(FTP_FOLDER_FOR_APKS)
        ftp_connection.cwd(FTP_FOLDER_FOR_APKS)

        logging.info("Connected.")

        for folder in [year, month, day]:
            if folder not in ftp_connection.nlst():
                ftp_connection.mkd(folder)
            ftp_connection.cwd(folder)

        logging.info("Uploading...")
        with open(filepath, "rb") as file:
            time.sleep(calculated_timeout)
            ftp_connection.storbinary(f"STOR {filename}", file,
                                    blocksize=CHUNK_SIZE_BYTES,
                                    callback=throttle_callback)


    except TimeoutError as e: 
        logging.error("Uploading error! Waiting timeout...")
        time.sleep(TIMEOUT)
        
        try: 
            ftp_connection.quit()
        except: 
            pass
        
        return upload_file_to_ftp(filename, filepath)
        
    except ftplib.all_errors as e: 

        try: 
            ftp_connection.quit() 
        except: 
            pass 
            
        return upload_file_to_ftp(filename, filepath)


    logging.info("Uploaded!")
    
    link_to_file = f"https://{SITE_DOMAIN_FOR_LINKS}{ftp_connection.pwd()}/{filename}"
    ftp_connection.quit()
    return link_to_file


def get_app_id_from_url(play_market_url):
    pattern = r"[?&]id=([a-zA-Z0-9._]+)"
    match = re.search(pattern, play_market_url)
    return match.group(1) if match else None

def get_download_url_selenium(app_id):
    url = f"https://apkcombo.com/downloader/?package={app_id}&device=phone"

    options = Options()
    options.add_argument("-headless")

    service = FirefoxService()
    try:
        driver = webdriver.Firefox(service=service, options=options)

    except Exception as e:
        logging.error("Selenium network error, waiting timeout...")
        time.sleep(TIMEOUT)
        return get_download_url_selenium(app_id)

    try:
        driver.get(url)
        link = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "a.variant"))
        )
        return link.get_attribute("href")
    except Exception as e:
        logging.error("Selenium network error, waiting timeout...")
        time.sleep(TIMEOUT)
        return get_download_url_selenium(app_id)
    finally:
        driver.quit()

def download_file(app_id, download_url):
    max_retries = 5
    apk_path = f"tmp/{app_id}.apk"

    for attempt in range(1, max_retries + 1):
        logging.info(f"[{attempt}/{max_retries}] Getting APK file link, id: {app_id}")

        if not download_url:
            logging.error("Can`t get link, waiting timeout...")
            time.sleep(TIMEOUT)
            continue

        logging.info(f"Downloadind APK file, id: {app_id}")
        
        if os.path.exists(apk_path):
            os.remove(apk_path)

        try:
            
            with requests.get(download_url, stream=True, timeout=TIMEOUT*2) as response:
                response.raise_for_status()

                with open(apk_path, "wb") as apk_file:
                    for chunk in response.iter_content(chunk_size=256 * 1024):
                        if chunk:
                            apk_file.write(chunk)
            
            logging.info(f"Downloaded! id: {app_id}")
            return True

        except Exception as e:
            logging.error(f"Uploading error: {e}. Waiting timeout...")
            time.sleep(TIMEOUT)

    logging.error(f"Can`t download file after {max_retries} retries, id: {app_id}")
    return False


def write_url_to_output_file(url):
    with open(OUTPUT_URLS_FILE, "a") as file:
        file.write(url + '\n')


def main():
    logging.info("Starting script.")

    logging.info("Opening URL list...")

    with open(URLS_FILE, 'r') as file:
        urls_list = file.readlines()

    logging.info(f"{len(urls_list)} URL.")

    for url in urls_list:
        url = url.strip()

        app_id = get_app_id_from_url(url)
        download_url = get_download_url_selenium(app_id)

        if app_id:
            if download_file(app_id, download_url):
                
                logging.info(f"Uploading file on server. id: {app_id}")

                link_to_file = upload_file_to_ftp(f"{app_id}.apk", f"tmp/{app_id}.apk")

                logging.info(f"File link: {link_to_file}")
                write_url_to_output_file(link_to_file)
                logging.info(f"Deleting temp APK file...")
                os.remove(f"tmp/{app_id}.apk")
            else:
                logging.error(f"Skipping URL, link error: {url}")
                continue
                
        else:
            logging.warning(f"Invalid link: {url}")


    logging.info("URL has ended, shut down script.")

if __name__ == "__main__":
    main()