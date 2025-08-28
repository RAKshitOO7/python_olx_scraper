from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
import urllib.parse
import pandas as pd
import re
import time

def get_driver_options():
    options = webdriver.ChromeOptions()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--ignore-certificate-errors")
    options.add_argument("--start-maximized")
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36")
    return options

def find_and_get_text(parent, selector):
    try:
        return parent.find_element(By.CSS_SELECTOR, selector).text
    except:
        return None

def scrape_query(driver, query, filter_config):

    encoded_query = urllib.parse.quote(query)
    url = f"https://www.olx.in/items/q-{encoded_query}"
    print(f"Navigating to: {url}")
    driver.get(url)
    try:
        close_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, 'button[data-aut-id="closeCross"]'))
        )
        close_button.click()
        print("Closed a popup by clicking the close button.")
    except TimeoutException:
        print("Popup close button not found. Trying to press ESCAPE key as a fallback.")
        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
        time.sleep(1)
        print("Sent ESCAPE key; assuming popup is closed.")

    item_selector_css = 'li[data-aut-id^="itemBox"]'
    try:
        print("\u23F3 Waiting for the main item container or 'no results' message...")
        item_list_container = (By.CSS_SELECTOR, 'ul[data-aut-id^="itemsList"]')
        no_results_message = (By.XPATH, "//*[contains(text(), 'No results found')]")
        WebDriverWait(driver, 20).until(
            EC.any_of(
                EC.visibility_of_element_located(item_list_container),
                EC.presence_of_element_located(no_results_message)
            )
        )
        if not driver.find_elements(By.CSS_SELECTOR, item_selector_css):
            print(" Page loaded, but it indicates 'No results found' or the item list is empty.")
            return []
        print("Initial page loaded with items.")
    except TimeoutException:
        print("Timed out waiting for page content. Skipping this query.")
        driver.save_screenshot(f"debug_timeout_{query}.png")
        print(f"Saved a screenshot to 'debug_timeout_{query}.png'.")
        return []

    item_selector = (By.CSS_SELECTOR, item_selector_css)
    load_more_button_selector = (By.CSS_SELECTOR, 'button[data-aut-id="btnLoadMore"]')

    while True:
        try:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1)
            load_more_button = WebDriverWait(driver, 7).until(
                EC.presence_of_element_located(load_more_button_selector)
            )

            item_count = len(driver.find_elements(*item_selector))
            print(f"🔄 Clicking 'Load more'... Found {item_count} items so far.")
            driver.execute_script("arguments[0].scrollIntoView(true);", load_more_button)
            time.sleep(0.5)
            driver.execute_script("arguments[0].click();", load_more_button)

      
            WebDriverWait(driver, 15).until(
                lambda d: len(d.find_elements(*item_selector)) > item_count
            )
        except TimeoutException:
            print("✅ No 'Load more' button found or no new items loaded. Assuming end of results.")
            break
    items = driver.find_elements(*item_selector)
    print(f"Scraping details for {len(items)} total items found...")
    data = []
    for i, item in enumerate(items):
        try:
            title = find_and_get_text(item, '[data-aut-id="itemTitle"]')
            price = find_and_get_text(item, '[data-aut-id="itemPrice"]')
            location = find_and_get_text(item, '[data-aut-id="item-location"]')
            link = item.find_element(By.TAG_NAME, 'a').get_attribute('href')

            if title and link:
                title_lower = title.lower()
                required = filter_config.get("required", [])
                exclude = filter_config.get("exclude", [])
                has_required = all(re.search(r'\b' + re.escape(k.lower()) + r'\b', title_lower) for k in required)
                has_excluded = any(re.search(r'\b' + re.escape(k.lower()) + r'\b', title_lower) for k in exclude)

                if has_required and not has_excluded:
                    data.append({
                        'Query': query,
                        'Title': title,
                        'Price': price,
                        'Location': location,
                        'Link': link
                    })
                elif has_excluded:
                    print(f"Filtering out '{title}' (contains excluded keyword).")
                else:
                    print(f"Filtering out '{title}' (missing required keyword).")

        except Exception as e:
            print(f" Could not process item #{i+1}, skipping. Error: {e}")
    return data

def main():

    SEARCH_QUERIES = {
        "car cover": {
            "required": ["car", "cover"],
            "exclude": ["bhk", "flat", "rent", "parking", "sofa", "jobs", "property", "sale", "plot"]
        },
    }

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=get_driver_options())
    all_data = []

    try:
        for query, filters in SEARCH_QUERIES.items():
            print(f"\n--- Scraping for query: '{query}' ---")
            query_data = scrape_query(driver, query, filters)
            all_data.extend(query_data)
            print(f"--- Found {len(query_data)} relevant items for '{query}' ---")
    finally:
        print("\nClosing the browser.")
        driver.quit()

    if not all_data:
        print("\nNo data was scraped. The output file will not be created.")
        return
    output_filename = 'olx_data_combined.xlsx'
    df = pd.DataFrame(all_data)
    df.to_excel(output_filename, index=False)
    print(f"\nScraping completed. {len(all_data)} total items saved to {output_filename}")

if __name__ == "__main__":
    main()
