import os
import re
from playwright.async_api import async_playwright

async def _do_hl_login(page):
    """
    Performs the full HL login sequence on the given page.
    Returns (success: bool, message: str)
    """
    username  = os.environ.get("HL_USERNAME")
    dob       = os.environ.get("HL_DOB")
    password  = os.environ.get("HL_PASSWORD")
    secure_pin = os.environ.get("HL_SECURE_PIN")

    # Map ordinal labels to digit positions (HL uses "1st", "2nd", etc.)
    ordinal_map = {"1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5, "6th": 6}

    step_info = "Navigating to Login Step 1"
    print(f"[HL SCRAPER] {step_info}...")
    await page.goto("https://online.hl.co.uk/my-accounts/login-step-one", wait_until="domcontentloaded")

    # --- Dismiss cookie banner if present ---
    step_info = "Dismissing cookie banner"
    print(f"[HL SCRAPER] {step_info}...")
    try:
        cookie_btn = page.locator("button:has-text('Accept all'), button:has-text('Accept essential cookies only')")
        if await cookie_btn.count() > 0:
            await cookie_btn.first.click()
            print("[HL SCRAPER] Cookie banner dismissed.")
            await page.wait_for_timeout(800)
        else:
            print("[HL SCRAPER] No cookie banner found.")
    except Exception as e:
        print(f"[HL SCRAPER] Cookie banner dismissal skipped: {e}")

    # --- Step 1: Username + DOB ---
    step_info = "Waiting for Username/DOB fields"
    await page.wait_for_selector("input[name='username']", timeout=15000)

    step_info = "Filling username"
    username_field = await page.query_selector("input[name='username']")
    if username_field:
        await username_field.fill(username)
    else:
        await page.get_by_label("Username", exact=False).first.fill(username)

    step_info = "Filling DOB"
    dob_field = await page.query_selector("input[name='date-of-birth']")
    if dob_field:
        await dob_field.fill(dob)
    else:
        await page.get_by_label("Date of birth", exact=False).first.fill(dob)

    step_info = "Submitting Step 1"
    print(f"[HL SCRAPER] {step_info}...")
    submit_button = page.locator("button[type='submit'], input[type='submit']").first
    await submit_button.click()

    # --- Step 2: Password + Secure PIN ---
    step_info = "Waiting for Login Step 2"
    print(f"[HL SCRAPER] {step_info}...")
    await page.wait_for_selector("input[type='password']", timeout=15000)

    step_info = "Filling Password"
    print(f"[HL SCRAPER] {step_info}...")
    password_filled = False
    password_field = await page.query_selector("input[type='password'][name='online-password']")
    if not password_field:
        password_field = await page.query_selector("input[type='password'][name='password']")
    if password_field:
        await password_field.fill(password)
        password_filled = True
        print("[HL SCRAPER] Password filled via name attribute.")
    else:
        for label_text in ["Online Password", "Password"]:
            try:
                label_match = page.get_by_label(label_text, exact=False)
                if await label_match.count() > 0:
                    await label_match.first.fill(password)
                    password_filled = True
                    print(f"[HL SCRAPER] Password filled via label '{label_text}'.")
                    break
            except:
                pass
    if not password_filled:
        print("[HL SCRAPER] WARNING: Could not find password field!")

    step_info = "Filling Secure PIN digits"
    print(f"[HL SCRAPER] {step_info}...")

    pin_fields = await page.locator("input[id^='secure-number']").all()
    if not pin_fields:
        pin_fields = await page.locator("input[name^='secure-number']").all()
    print(f"[HL SCRAPER] Found {len(pin_fields)} secure number input fields.")

    digits_filled = 0
    for field in pin_fields:
        html_id = await field.get_attribute("id") or ""

        nearby_text = await field.evaluate("""(element) => {
            if (element.labels && element.labels.length > 0) {
                let t = element.labels[0].innerText.trim();
                if (t) return t;
            }
            let parent = element.parentElement;
            if (parent) {
                let t = parent.innerText.trim();
                if (t) return t;
            }
            let prev = element.previousElementSibling;
            if (prev) {
                let t = prev.innerText.trim();
                if (t) return t;
            }
            return '';
        }""")

        print(f"[HL SCRAPER]   Field '{html_id}' nearby text: '{nearby_text}'")

        digit_index = None
        for ordinal, pos in ordinal_map.items():
            if ordinal in nearby_text.lower():
                digit_index = pos - 1
                break

        if digit_index is None:
            match = re.search(r'\b([1-6])\b', nearby_text)
            if match:
                digit_index = int(match.group(1)) - 1

        if digit_index is not None and 0 <= digit_index < len(secure_pin):
            print(f"[HL SCRAPER]   -> Filling PIN digit {digit_index+1} into field '{html_id}'")
            await field.fill(secure_pin[digit_index])
            digits_filled += 1
        else:
            print(f"[HL SCRAPER]   -> Could not determine digit position for field '{html_id}'")

    print(f"[HL SCRAPER] Filled {digits_filled} PIN digits.")
    if digits_filled == 0:
        print("[HL SCRAPER] WARNING: No PIN digits were matched! Login will likely fail.")

    step_info = "Submitting Step 2"
    print(f"[HL SCRAPER] {step_info}...")
    await page.locator("button[type='submit'], input[type='submit']").first.click()

    # --- Step 3: Wait for dashboard ---
    step_info = "Waiting for Dashboard"
    print(f"[HL SCRAPER] {step_info}...")
    await page.wait_for_load_state("networkidle", timeout=30000)

    # Check for "not recognised" error before anything else
    page_text = await page.locator("body").inner_text()
    if "not recognised" in page_text.lower() or "not recognized" in page_text.lower():
        await page.screenshot(path="hl_debug_screen.png")
        return False, f"HL rejected credentials at Step 2 ('Your details were not recognised'). URL: {page.url}"

    if "£" not in page_text:
        await page.screenshot(path="hl_debug_screen.png")
        return False, (
            f"Cannot find £ symbol on dashboard. URL: {page.url}\n\n"
            f"Page Text Snippet:\n{page_text[:2000]}"
        )

    return True, page_text


async def get_hl_balance() -> str:
    """Logs into Hargreaves Lansdown and returns the text of the portfolio dashboard."""
    username  = os.environ.get("HL_USERNAME")
    dob       = os.environ.get("HL_DOB")
    password  = os.environ.get("HL_PASSWORD")
    secure_pin = os.environ.get("HL_SECURE_PIN")

    if not all([username, dob, password, secure_pin]):
        return "Error: Hargreaves Lansdown credentials are not fully set in the .env file."

    async with async_playwright() as p:
        max_attempts = 2
        for attempt in range(1, max_attempts + 1):
            print(f"[HL SCRAPER] === Attempt {attempt} of {max_attempts} ===")
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            try:
                success, result = await _do_hl_login(page)
            except Exception as e:
                # Capture page state for debugging
                try:
                    await page.screenshot(path="hl_debug_screen.png")
                    current_url = page.url
                    html_snippet = (await page.locator("body").inner_text())[:2000]
                except:
                    current_url = "Unknown"
                    html_snippet = "Could not retrieve page text."
                success = False
                result = (
                    f"Exception during login: {str(e)}\n"
                    f"URL: {current_url}\n"
                    f"Page Text Snippet:\n{html_snippet}"
                )
            finally:
                await browser.close()

            if success:
                print("[HL SCRAPER] Success!")
                content_text = result
                return (
                    "Successfully logged into Hargreaves Lansdown. "
                    "Here is the raw page data for the portfolio "
                    "(parse the balance accurately and present it nicely):\n\n"
                    + content_text[:4000]
                )

            print(f"[HL SCRAPER] Attempt {attempt} failed: {result}")
            if attempt < max_attempts:
                print("[HL SCRAPER] Retrying with a fresh browser context in 5 seconds...")
                import asyncio
                await asyncio.sleep(5)

        return f"Error scraping Hargreaves Lansdown after {max_attempts} attempts.\n\nLast error: {result}"
