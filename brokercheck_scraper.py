import os
import time
import random
import re
import pandas as pd

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
)

# --- CONFIGURE THESE ---
INPUT_CSV  = "names2.csv"                   # input file, with ClientID in col A and Name in col B
OUTPUT_CSV = "brokercheck_contacts.csv"
# -------------------------

# resolve chromedriver next to this script
root        = os.path.dirname(os.path.abspath(__file__))
driver_bin  = "chromedriver.exe" if os.name == "nt" else "chromedriver"
driver_path = os.path.join(root, driver_bin)

# read ClientID and Name from the first two columns
df         = pd.read_csv(INPUT_CSV, dtype=str)
id_col     = df.columns[0]
name_col   = df.columns[1]
client_ids = df[id_col].fillna("").tolist()
names      = df[name_col].fillna("").tolist()

# Selenium setup
opts = webdriver.ChromeOptions()
opts.add_argument("--start-maximized")
opts.add_experimental_option("excludeSwitches", ["enable-automation"])
opts.add_experimental_option("useAutomationExtension", False)
opts.add_argument("--disable-blink-features=AutomationControlled")
opts.add_argument(
    "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
)

service = Service(executable_path=driver_path)
driver  = webdriver.Chrome(service=service, options=opts)
wait    = WebDriverWait(driver, 10)

results = []

for client_id, name in zip(client_ids, names):
    driver.get("https://brokercheck.finra.org/")
    time.sleep(random.uniform(2, 4))

    # Accept cookies
    try:
        btn = wait.until(EC.element_to_be_clickable((
            By.XPATH,
            "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), 'accept')]"
        )))
        btn.click()
        time.sleep(1)
    except TimeoutException:
        pass

    # Find search inputs
    name_css = (
        "input[formcontrolname='individualNameCrd'],"
        "input[aria-label='individual-name'],"
        "input[placeholder='Name'],"
        "input[name='name'],"
        "input[id*='name']"
    )
    firm_css = (
        "input[formcontrolname='firmNameCrd'],"
        "input[aria-label='firm-name'],"
        "input[placeholder='Firm'],"
        "input[name='firm'],"
        "input[id*='firm']"
    )

    try:
        name_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, name_css)))
        firm_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, firm_css)))
    except TimeoutException as e:
        print(f"[{name}] ❌ Search inputs never appeared: {e}")
        results.append({
            "ClientID":      client_id,
            "Name":          name,
            "Address Line1": "",
            "Address Line2": "",
            "City":          "",
            "State":         "",
            "ZIP":           "",
            "URL":           "",
            "Firm":          ""
        })
        continue

    # Fill search form
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", name_input)
    time.sleep(0.3)
    name_input.clear()
    name_input.send_keys(name)

    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", firm_input)
    time.sleep(0.3)
    firm_input.clear()
    firm_input.send_keys("Raymond James")

    time.sleep(random.uniform(0.5, 1.0))

    # Click Search
    try:
        driver.find_element(By.XPATH, "//button[normalize-space()='Search']").click()
    except NoSuchElementException:
        try:
            driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        except:
            print(f"[{name}] ❌ Could not click Search")
            results.append({
                "ClientID":      client_id,
                "Name":          name,
                "Address Line1": "",
                "Address Line2": "",
                "City":          "",
                "State":         "",
                "ZIP":           "",
                "URL":           "",
                "Firm":          ""
            })
            continue

    time.sleep(random.uniform(3, 5))

    # Click More Details
    url = ""
    try:
        more_btn = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "button[aria-label='more details']")))
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", more_btn)
        time.sleep(0.3)
        try:
            more_btn.click()
        except ElementClickInterceptedException:
            driver.execute_script("arguments[0].click();", more_btn)
        time.sleep(random.uniform(3, 5))
        url = driver.current_url
        print(f"[{name}] ▶ Clicked More Details → {url}")
    except TimeoutException:
        print(f"[{name}] ⚠️ No 'More Details' button found")
        results.append({
            "ClientID":      client_id,
            "Name":          name,
            "Address Line1": "",
            "Address Line2": "",
            "City":          "",
            "State":         "",
            "ZIP":           "",
            "URL":           "",
            "Firm":          ""
        })
        continue

    # Scrape address block
    address1 = address2 = city = state = zipcode = ""
    try:
        block = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "investor-tools-address")))
        raw_lines = block.text.splitlines()
        lines = [ln.strip() for ln in raw_lines if ln.strip() and not ln.strip().startswith("+")]

        if len(lines) >= 1:
            address1 = lines[0]
        if len(lines) >= 2:
            address2 = lines[1]
        if len(lines) >= 3:
            city_part, rest = lines[2].split(",", 1)
            city = city_part.strip()
            parts = rest.strip().split()
            state   = parts[0]
            zipcode = parts[1] if len(parts) > 1 else ""
    except Exception as e:
        print(f"[{name}] ⚠️ Failed to parse address block: {e}")

    # Scrape firm name
    firm_name = ""
    try:
        span = driver.find_element(By.CSS_SELECTOR, "span.font-semibold.text-primary-60")
        firm_name = span.text.strip()
    except NoSuchElementException:
        # could not find the firm span
        pass

    # Collect result
    print(f"{name} → {address1} | {address2} | {city}, {state} {zipcode} | {firm_name}")
    results.append({
        "ClientID":      client_id,
        "Name":          name,
        "Address Line1": address1,
        "Address Line2": address2,
        "City":          city,
        "State":         state,
        "ZIP":           zipcode,
        "URL":           url,
        "Firm":          firm_name
    })

driver.quit()

# Write out CSV with exact column order
output_df = pd.DataFrame(results, columns=[
    "ClientID",
    "Name",
    "Address Line1",
    "Address Line2",
    "City",
    "State",
    "ZIP",
    "URL",
    "Firm"
])
output_df.to_csv(OUTPUT_CSV, index=False)
print(f"\n✅ Done — results in {OUTPUT_CSV}")
