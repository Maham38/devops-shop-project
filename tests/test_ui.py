import os

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait


def place_order(driver, product_index, quantity):
    Select(driver.find_element(By.ID, "product")).select_by_index(product_index)
    box = driver.find_element(By.ID, "quantity")
    box.clear()
    box.send_keys(str(quantity))
    driver.find_element(By.ID, "place-order").click()
    return WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.ID, "message")))


def test_home_page_lists_products(driver, base_url):
    driver.get(base_url)
    assert "Mini Shop" in driver.title
    items = driver.find_elements(By.CSS_SELECTOR, "#product-list li")
    assert len(items) >= 3
    assert "Laptop" in " ".join(i.text for i in items)


def test_place_order_successfully(driver, base_url):
    driver.get(base_url)
    message = place_order(driver, 1, 2)
    assert "Order placed" in message.text
    assert "Headphones" in message.text


def test_order_appears_in_history(driver, base_url):
    driver.get(base_url)
    place_order(driver, 2, 1)
    rows = driver.find_elements(By.CSS_SELECTOR, "#orders tbody tr")
    assert len(rows) >= 1
    assert "Keyboard" in rows[0].text  # newest order is listed first


def test_order_rejected_when_stock_is_insufficient(driver, base_url):
    driver.get(base_url)
    message = place_order(driver, 0, 10_000_000)
    assert "Insufficient stock" in message.text


@pytest.mark.skipif(not os.environ.get("FORCE_FAIL"), reason="demo test: set FORCE_FAIL=1 to see screenshot capture")
def test_demo_failure_captures_screenshot(driver, base_url):
    driver.get(base_url)
    assert "This text does not exist" in driver.page_source
