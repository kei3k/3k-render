import undetected_chromedriver as uc
import time
print("Starting...")
try:
    options = uc.ChromeOptions()
    # options.add_argument("--headless")
    driver = uc.Chrome(options=options, version_main=144)
    print("Driver started!")
    driver.get("https://www.google.com")
    print("Title:", driver.title)
    driver.quit()
    print("Done!")
except Exception as e:
    print("Error:", e)
