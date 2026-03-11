import asyncio
import re
from playwright.async_api import async_playwright

async def get_element_text(locator, default="N/A"):
    try:
        if await locator.count() > 0:
            text = await locator.first.inner_text()
            return text.strip().replace('\n', ' ')
    except:
        pass
    return default

async def crawl_restaurant_details(keyword, limit=2):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(locale="en-US")
        page = await context.new_page()
        
        print(f"🔍 Đang tìm kiếm: {keyword}")
        await page.goto(f"https://www.google.com/maps/search/{keyword.replace(' ', '+')}")      
        item_selector = 'a[href*="/maps/place/"]'      
        try:
            await page.wait_for_selector(f'{item_selector}, h1.DUwDvf', timeout=10000)
        except Exception as e:
            print(f"❌ Không tìm thấy kết quả hoặc bị timeout cho {keyword}: {e}")
            return results
            
        results = []
        is_direct_hit = False
        
        h1_loc = page.locator('h1.DUwDvf')
        if await h1_loc.count() > 0 and await h1_loc.first.is_visible():
            is_direct_hit = True
            
        if is_direct_hit:
            print(f"🎯 Đã vào thẳng trang chi tiết địa điểm cho: {keyword}")
            items = []
            loop_count = 1
        else:
            items = await page.locator(item_selector).all()
            loop_count = min(limit, len(items))

        for i in range(loop_count):
            try:
                if not is_direct_hit:
                    await items[i].click()
                    await page.wait_for_timeout(3000) 
                
                # Cực kỳ quan trọng: Lấy panel hiển thị chi tiết (là thẻ main cuối cùng) thay vì lấy cả panel danh sách
                panel = page.locator('div[role="main"]').last
                
                # --- Retry logic mechanism ---
                # Đợi một chút để UI ổn định và render đầy đủ các thông tin
                await page.wait_for_timeout(2000)
                
                business_name = "N/A"
                rating = "N/A"
                reviews_total = "N/A"
                is_menu_available = False
                total_photos = "N/A"
                phone_number = "N/A"
                website = "N/A"

                for attempt in range(3):
                    # --- 1. Thông tin cơ bản ---
                    if business_name == "N/A":
                        business_name = await get_element_text(panel.locator('h1.DUwDvf'))
                        
                    if rating == "N/A" or rating == "":
                        rating_el = panel.locator('span[aria-label*="star" i]').first
                        if await rating_el.count() > 0:
                            rating_text = await rating_el.get_attribute('aria-label')
                            if rating_text:
                                match = re.search(r'([\d.]+)', rating_text)
                                if match:
                                    rating = match.group(1)
                            if rating == "N/A" or rating == "":
                                rating = await get_element_text(rating_el)
                                
                    if reviews_total == "N/A" or reviews_total == "":
                        # Cách 1: Lấy review count ngay từ bên cạnh số sao (ví dụ: "4.9 (21,893)")
                        rating_el = panel.locator('span[aria-label*="star" i]').first
                        if await rating_el.count() > 0:
                            parent_rating = rating_el.locator('xpath=..')
                            if await parent_rating.count() > 0:
                                parent_text = await parent_rating.inner_text()
                                match = re.search(r'\(([\d.,]+)\)', parent_text)
                                if match:
                                    reviews_total = match.group(1).replace(',', '').replace('.', '')
                                    
                        # Cách 2: Nếu vẫn không thấy, quét trên 30 thẻ hiển thị đầu trang
                        if reviews_total == "N/A" or reviews_total == "":
                            for tag in ['button', 'span', 'div']:
                                els = await panel.locator(tag).all()
                                for el in els[:30]: 
                                    try:
                                        txt = await el.inner_text()
                                        txt = txt.strip()
                                        match = re.search(r'^\(([\d.,]+)\)$', txt)
                                        if not match:
                                            match = re.search(r'^([\d.,]+)\s+(?:reviews?|bài đánh giá)$', txt, re.IGNORECASE)

                                            
                                        if match:
                                            reviews_total = match.group(1).replace(',', '').replace('.', '')
                                            break
                                    except:
                                        pass
                                if reviews_total != "N/A" and reviews_total != "":
                                    break
                                    
                        # Cách 3: Lấy từ aria-label của button/span reviews (ví dụ "76 reviews")
                        if reviews_total == "N/A" or reviews_total == "":
                            rev_btn = panel.locator('button[aria-label*="reviews" i], button[aria-label*="đánh giá" i], span[aria-label*="reviews" i], span[aria-label*="đánh giá" i]').first
                            if await rev_btn.count() > 0:
                                aria = await rev_btn.get_attribute('aria-label')
                                if aria:
                                    match = re.search(r'([\d.,]+)(?:\s*reviews?|\s*bài đánh giá)', aria, re.IGNORECASE)
                                    if match:
                                        reviews_total = match.group(1).replace(',', '').replace('.', '')
                                    else:
                                        match = re.search(r'\(([\d.,]+)\)', aria)
                                        if match:
                                            reviews_total = match.group(1).replace(',', '').replace('.', '')
                                        else:
                                            nums = re.findall(r'([\d.,]+)', aria)
                                            if len(nums) > 1:
                                                reviews_total = nums[-1].replace(',', '').replace('.', '')
                                            elif len(nums) == 1:
                                                reviews_total = nums[0].replace(',', '').replace('.', '')
                    
                    if phone_number == "N/A":
                        # Selector thường có data-tooltip chứa chữ "phone number" hoặc aria-label chứa "Phone"
                        phone_btn = panel.locator('button[data-tooltip*="phone number" i], button[data-item-id^="phone:tel:"]').first
                        if await phone_btn.count() > 0:
                            raw_phone = await get_element_text(phone_btn)
                            # Bỏ các ký tự rác (ví dụ: icon điện thoại)
                            match = re.search(r'([\+0-9\s]+)', raw_phone)
                            if match:
                                phone_number = match.group(1).strip()
                            else:
                                phone_number = raw_phone
                            
                    if website == "N/A":
                        # Selector cho website thường là thẻ a có data-item-id="authority" hoặc data-tooltip chứa "website"
                        web_link = panel.locator('a[data-item-id="authority"], a[data-tooltip*="website" i]').first
                        if await web_link.count() > 0:
                            href = await web_link.get_attribute("href")
                            if href:
                                website = href

                    # is_menu_available
                    menu_btn = panel.get_by_role("button", name=re.compile(r"^(Menu|Thực đơn)$", re.IGNORECASE))
                    if await menu_btn.count() > 0:
                        is_menu_available = True
                    else:
                        menu_tab = panel.get_by_role("tab", name=re.compile(r"^(Menu|Thực đơn)$", re.IGNORECASE))
                        is_menu_available = await menu_tab.count() > 0

                    if total_photos == "N/A":
                        # total_photos: Mở tab ảnh để lấy số lượng ảnh
                        try:
                            photo_cover_btn = panel.locator('button[aria-label*="Photo of"]').first
                            if await photo_cover_btn.count() == 0:
                                photo_cover_btn = panel.locator('button[aria-label*="Ảnh của"]').first
                                
                            if await photo_cover_btn.count() > 0:
                                await photo_cover_btn.click()
                                await page.wait_for_timeout(2000)
                                
                                gallery_panel = page.locator('div[role="main"]').nth(1) if await page.locator('div[role="main"]').count() > 1 else page.locator('div[role="main"]')
                                
                                all_tab = gallery_panel.locator('button', has_text=re.compile(r'^(All|Tất cả)$', re.IGNORECASE))
                                if await all_tab.count() > 0:
                                    parent_div = all_tab.first.locator('..')
                                    parent_text = await parent_div.inner_text()
                                    match = re.search(r'([\d.,]+)', parent_text)
                                    if match:
                                        total_photos = match.group(1).replace(',', '').replace('.', '')
                                        
                                if total_photos == "N/A":
                                    gal_buttons = gallery_panel.locator('button').all()
                                    for btn in await gal_buttons:
                                        txt = await btn.inner_text()
                                        match = re.search(r'(?:All|Tất cả)[^\d]*([\d.,]+)', txt, re.IGNORECASE)
                                        if match:
                                            total_photos = match.group(1).replace(',', '').replace('.', '')
                                            break
                                        
                                close_btn = page.locator('button[aria-label="Close"], button[aria-label="Đóng"]').first
                                if await close_btn.count() > 0:
                                    await close_btn.click()
                                    await page.wait_for_timeout(1000)
                        except Exception as e:
                            print(f"Error getting photos: {e}")
                            pass

                    # Nếu đã lấy đủ thì break thoát vòng lặp retry
                    if reviews_total != "N/A" and total_photos != "N/A":
                        break
                    
                    # Nếu chưa thấy yếu tố, có thể nội dung đang tải lười (lazy load), ta kéo chuột xuống xíu
                    try:
                        await page.evaluate("() => { const els = document.querySelectorAll('div[role=\"main\"]'); if(els.length) els[els.length-1].scrollBy(0, 200); }")
                    except:
                        pass
                    await page.wait_for_timeout(1500)

                # --- 2. review_list: Lấy bình luận ---
                review_list = []
                review_tab = panel.get_by_role("tab", name=re.compile(r"Reviews", re.IGNORECASE))
                if await review_tab.count() > 0:
                    await review_tab.click()
                    await page.wait_for_timeout(2000)
                    # Chờ cho container chứa comment xuất hiện
                    comment_elements = page.locator('span.wiI79f')
                    count = await comment_elements.count()
                    for j in range(min(5, count)):
                        review_list.append(await comment_elements.nth(j).inner_text())

                # --- 3. business_summary: Giới thiệu ---
                business_summary = ""
                about_tab = panel.get_by_role("tab", name=re.compile(r"About", re.IGNORECASE))
                if await about_tab.count() > 0:
                    await about_tab.click()
                    await page.wait_for_timeout(1500)
                    summary_el = page.locator('div.PYvS2b').first
                    if await summary_el.is_visible():
                        business_summary = await summary_el.inner_text()
                    else:
                        business_summary = await get_element_text(page.locator('div[role="region"] div.fontBodyMedium').first, "")

                # Quay lại Tổng quan
                overview_tab = panel.get_by_role("tab", name=re.compile(r"Overview", re.IGNORECASE))
                if await overview_tab.count() > 0:
                    await overview_tab.click()

                results.append({
                    "business_name": business_name,
                    "rating": rating,
                    "reviews_total": reviews_total,
                    "review_list": review_list,
                    "is_menu_available": is_menu_available,
                    "total_photos": total_photos,
                    "phone_number": phone_number,
                    "website": website,
                    "business_summary": business_summary.strip()
                })
                print(f"✅ Đã crawl xong: {business_name}")

            except Exception as e:
                print(f"❌ Lỗi ở quán {i+1}: {str(e)[:100]}")

        await browser.close()
        return results

if __name__ == "__main__":
    data = asyncio.run(crawl_restaurant_details("Phở sướng cô mười", 2))
    import json
    print(json.dumps(data, indent=4, ensure_ascii=False))
    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)