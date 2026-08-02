# ==========================================
# 3. プロキシ(ScraperAPI)経由でメルカリHTML取得（タイムアウト対策版）
# ==========================================
def fetch_mercari_via_scraperapi(keyword, api_key):
    """メルカリのBot対策をプロキシで迂回してHTML取得"""
    target_url = f"https://jp.mercari.com/search?keyword={urllib.parse.quote(keyword)}&status=on_sale"
    
    # ScraperAPIパラメータ（日本のIPを指定 + レンダリング指定）
    api_url = (
        f"http://api.scraperapi.com?"
        f"api_key={api_key}&"
        f"url={urllib.parse.quote(target_url)}&"
        f"render=true&"
        f"country_code=jp"
    )
    
    extracted_items = []
    try:
        # タイムアウトを 30秒 ➔ 60秒 に延長
        res = requests.get(api_url, timeout=60)
        
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            items_raw = soup.find_all("a", href=re.compile(r"/item/m"))
            
            for a in items_raw:
                title = a.get("aria-label", "") or a.text
                href = "https://jp.mercari.com" + a["href"]
                
                img_tag = a.find("img")
                img_url = img_tag["src"] if img_tag and "src" in img_tag.attrs else None
                
                price_match = re.search(r"([0-9,]+)", a.text.replace("¥", ""))
                price_num = int(price_match.group(1).replace(",", "")) if price_match else 0
                
                if img_url and price_num > 0:
                    extracted_items.append({
                        "title": title,
                        "price": price_num,
                        "img_url": img_url,
                        "url": href
                    })
        else:
            st.error(f"ScraperAPI エラー (ステータスコード: {res.status_code})")
            
    except requests.exceptions.Timeout:
        st.error("⏰ 通信がタイムアウトしました。メルカリ側の応答が遅延しています。もう一度ボタンを押してみてください。")
    except Exception as e:
        st.error(f"通信エラーが発生しました: {e}")
        
    return extracted_items
