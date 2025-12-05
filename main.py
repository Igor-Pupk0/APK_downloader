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



def upload_file_to_ftp(filename, filepath):

    AVG_SPEED_MBPS = 1.0
    MIN_TIMEOUT = 30
    MAX_TIMEOUT = 600   

    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
    calculated_timeout = max(MIN_TIMEOUT, min(file_size_mb / AVG_SPEED_MBPS, MAX_TIMEOUT))


    today = datetime.now()
    year = str(today.year)
    month = str(today.month).zfill(2)
    day = str(today.day).zfill(2)

    
    
    ftp_connection = ftplib.FTP()
    try:
        ftp_connection.connect(FTP_SERVER_DOMAIN, FTP_SERVER_PORT, timeout=calculated_timeout)
    except:
        logging.error("Не удалось подключиться к FTP серверу, жду таймаут...")
        time.sleep(TIMEOUT)
        
        return upload_file_to_ftp(filename, filepath)
    
    ftp_connection.login(user=FTP_USERNAME, passwd=FTP_PASSWORD)

    if FTP_FOLDER_FOR_APKS[1:] not in ftp_connection.nlst():
        ftp_connection.mkd(FTP_FOLDER_FOR_APKS)
    ftp_connection.cwd(FTP_FOLDER_FOR_APKS)

    logging.info("Подключение успешно.")

    for folder in [year, month, day]:
        if folder not in ftp_connection.nlst():
            ftp_connection.mkd(folder)
        ftp_connection.cwd(folder)

    logging.info("Загружаю файл...")
    try:
        with open(filepath, "rb") as file:
            ftp_connection.storbinary(f"STOR {filename}", file)

    except:
        logging.error("Таймаут!")
    finally:
        logging.info("Файл был загружен на сервер!")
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
    driver = webdriver.Firefox(service=service, options=options)

    try:
        driver.get(url)
        link = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "a.variant"))
        )
        return link.get_attribute("href")
    except Exception as e:
        logging.error(f"Selenium сетевая ошибка, жду таймаут...")
        time.sleep(TIMEOUT)
        return get_download_url_selenium(app_id)
    finally:
        driver.quit()

def download_file(app_id):
    max_retries = 5
    apk_path = f"tmp/{app_id}.apk"

    for attempt in range(1, max_retries + 1):
        logging.info(f"[{attempt}/{max_retries}] Получаю ссылку для скачивания APK файла, id: {app_id}")
        download_url = get_download_url_selenium(app_id)

        if not download_url:
            logging.error("Не удалось получить ссылку, повторяю...")
            time.sleep(TIMEOUT)
            continue

        logging.info(f"Скачиваю APK файл, id: {app_id}")

        downloaded = 0
        if os.path.exists(apk_path):
            downloaded = os.path.getsize(apk_path)

        try:
            with requests.get(download_url, stream=True, timeout=TIMEOUT*3) as response:
                response.raise_for_status()

                mode = "ab" if downloaded > 0 else "wb"

                with open(apk_path, mode) as apk_file:
                    for chunk in response.raw.stream(256 * 1024, decode_content=False):
                        try:
                            if chunk:
                                apk_file.write(chunk)
                        except Exception as e:
                            logging.error(f"Ошибка записи chunk: {e}")
                            break  

            logging.info(f"Файл скачан! id: {app_id}")
            return True

        except Exception as e:
            logging.error(f"Ошибка загрузки: {e}. Жду таймаут...")
            time.sleep(TIMEOUT)

    logging.error(f"Не удалось скачать файл после {max_retries} попыток, id: {app_id}")
    return False


def write_url_to_output_file(url):
    with open(OUTPUT_URLS_FILE, "a") as file:
        file.write(url + '\n')


def main():
    logging.info("Запускаю парсер.")

    logging.info("Открываю список с URL...")

    with open(URLS_FILE, 'r') as file:
        urls_list = file.readlines()

    logging.info(f"{len(urls_list)} URL адресов загружено.")

    for url in urls_list:
        if url[-1:-0] == '\n':
            url = url[:-1]

        app_id = get_app_id_from_url(url)

        if app_id:
            while True:
                resp = download_file(app_id)
                if resp == True:
                    break
                
            logging.info(f"Загружаю файл на сервер. id: {app_id}")

            link_to_file = upload_file_to_ftp(f"{app_id}.apk", f"tmp/{app_id}.apk")

            logging.info(f"Ссылка на файл: {link_to_file}")
            write_url_to_output_file(link_to_file)
            logging.info(f"Удаляю временный APK файл...")
            os.remove(f"tmp/{app_id}.apk")
                
        else:
            logging.warning(f"Не удалось вытащить id приложения из ссылки")


    logging.info("URL адреса закончились, завершаю работу.")

if __name__ == "__main__":
    main()