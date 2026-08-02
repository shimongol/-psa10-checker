import streamlit as st
import cv2
import numpy as np
import easyocr
import pandas as pd
import requests
from bs4 import BeautifulSoup
import re
import urllib.parse
from PIL import Image
import io
import time

# ページ基本設定
st.set_page_config(page_title="PSA10 画像解析・カスタム条件自動抽出", layout="wide")

# ==========================================
# 1. パスワード認証 (1234)
# ==========================================
def check_password():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if st.session_state.authenticated:
        return True

    st.title("🔒 ログイン")
    st.caption("仲間内限定ツールです。パスワードを入力してください。")
    
    user_password = st.text_input("パスワード", type="password")
    
    if st.button("ログイン"):
        if user_password == "1234":
            st.session_state.authenticated = True
            st.success("認証に成功しました！")
            st.rerun()
        else:
            st.error("パスワードが違います。")
            
    return False

if not check_password():
    st.stop()

# ==========================================
# 2. 無料OCRエンジン初期化
# ==========================================
@st.cache_resource
def load_ocr():
    return easyocr.Reader(['en'], gpu=False)

reader = load_ocr()

# ==========================================
# 3. 各種パイプライン処理関数
# ==========================================

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# STEP 2: 画像ダウンロード
def download_image(img_url):
    try:
        res = requests.get(img_url, headers=HEADERS, timeout=5)
        if res.status_code == 200:
            return res.content
    except Exception:
        pass
    return None

# STEP 3: OpenCVでSOLD OUT判定・除外
def is_sold_out(image_bytes):
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return True
    
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    lower_red1 = np.array([0, 100, 100])
    upper_red1 = np.array([10, 255, 255])
    lower_red2 = np.array([160, 100, 100])
    upper_red2 = np.array([180, 255, 255])
    
    mask = cv2.inRange(hsv, lower_red1, upper_red1) + cv2.inRange(hsv, lower_red2, upper_red2)
    height, width, _ = img.shape
    top_left = mask[0:int(height*0.35), 0:int(width*0.35)]
    red_ratio = np.sum(top_left > 0) / top_left.size
    
    return red_ratio > 0.15 # 左上の赤枠率15%以上でSOLD扱い

# STEP 4: OCRでPSA10ラベル確認
def is_valid_psa10_label(image_bytes):
    try:
        results = reader.readtext(image_bytes)
        text_combined = " ".join([text[1].upper() for text in results])
        if "10" in text_combined and ("GEM" in text_combined or "PSA" in text_combined):
            return True, text_combined
    except Exception:
        pass
    return False, ""

# STEP 5: eBay API / リアルタイム落札相場取得 (USD)
def fetch_ebay_sold_price(keyword):
    clean_kw = re.sub(r"[^\w\s]", "", keyword)
    search_url = f"https://www.ebay.com/sch/i.html?_nkw={urllib.parse.quote(clean_kw)}+PSA+10&_sacat=0&LH_Sold=1&LH_Complete=1"
    
    try:
        res = requests.get(search_url, headers=HEADERS, timeout=8)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            price_elements = soup.find_all("span", class_="s-item__price")
            prices = []
            for elem in price_elements:
                p_text = elem.text.replace("$", "").replace(",", "").strip()
                match = re.search(r"([0-9]+\.?[0-9]*)", p_text)
                if match:
                    prices.append(float(match.group(1)))
            
            if prices:
                valid_prices = prices[:5]
                return round(sum(valid_prices) / len(valid_prices), 2)
    except Exception:
        pass
    return None

# STEP 6: 純利益計算
def calculate_net_profit(mercari_price, ebay_usd, usd_jpy, ebay_fee, fx_fee, shipping_jpy):
    sales_jpy = ebay_usd * usd_jpy
    fee_total = (sales_jpy * ebay_fee) + (sales_jpy * fx_fee)
    net_revenue = sales_jpy - fee_total - shipping_jpy
    net_profit = net_revenue - mercari_price
    margin = net_profit / mercari_price if mercari_price > 0 else 0
    return round(net_profit), margin

# ==========================================
# 4. メインUI画面
# ==========================================
st.title("PSA10 画像解析・リアルタイム自動抽出")

st.sidebar.header("🔍 検索・フィルター条件")

search_keyword = st.sidebar.text_input("検索キーワード", value="ポケモンカード PSA10")

# 💡 金額変更機能（海外落札相場の下限設定）
min_ebay_usd = st.sidebar.number_input(
    "海外落札相場の最低基準額 ($)", 
    min_value=100, 
    max_value=10000, 
    value=500, 
    step=50,
    help="指定した金額以上の海外相場を持つカードだけを抽出します。"
)

target_margin_pct = st.sidebar.slider("目標純利益率 (%)", min_value=5, max_value=100, value=20, step=5)

with st.sidebar.expander("各種手数料・為替設定"):
    usd_jpy = st.number_input("為替レート (1USD=円)", value=155.0)
    ebay_fee = st.number_input("eBay手数料 (%)", value=13.5) / 100
    fx_fee = st.number_input("為替・送金手数料 (%)", value=3.0) / 100
    shipping_jpy = st.number_input("国際送料目安 (円)", value=2500)

target_margin = target_margin_pct / 100.0

# ==========================================
# 5. パイプライン実行処理
# ==========================================
if st.button(f"🚀 海外相場 ${min_ebay_usd}以上の20銘柄抽出を開始", type="primary"):
    results = []
    
    status_text = st.empty()
    progress_bar = st.progress(0)
    
    # STEP 1: メルカリ検索結果のHTML解析
    status_text.text("1/6: メルカリから最新の出品情報を取得中...")
    mercari_url = f"https://jp.mercari.com/search?keyword={urllib.parse.quote(search_keyword)}"
    
    try:
        res = requests.get(mercari_url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        items_raw = soup.find_all("a", href=re.compile(r"/item/m"))
        
        extracted_candidates = []
        for a in items_raw:
            title = a.get("aria-label", "") or a.text
            href = "https://jp.mercari.com" + a["href"]
            
            img_tag = a.find("img")
            img_url = img_tag["src"] if img_tag and "src" in img_tag.attrs else None
            
            price_match = re.search(r"([0-9,]+)", a.text.replace("¥", ""))
            price_num = int(price_match.group(1).replace(",", "")) if price_match else 0
            
            if img_url and price_num > 0:
                extracted_candidates.append({
                    "title": title,
                    "price": price_num,
                    "img_url": img_url,
                    "url": href
                })

        status_text.text(f"2/6: 候補画像をダウンロード・解析中 (目標: 海外相場 ${min_ebay_usd}以上を20件)...")
        
        target_count = 0
        for idx, item in enumerate(extracted_candidates):
            # STEP 2: 画像ダウンロード
            img_bytes = download_image(item["img_url"])
            if not img_bytes:
                continue
                
            # STEP 3: OpenCVでSOLD OUT除外
            if is_sold_out(img_bytes):
                continue
                
            # STEP 4: OCRでPSA10ラベル確認
            is_psa10, detected_text = is_valid_psa10_label(img_bytes)
            if not is_psa10:
                continue
                
            # STEP 5: eBay API (落札価格取得)
            ebay_usd = fetch_ebay_sold_price(item["title"])
            
            # 条件判定: 設定した金額 ($min_ebay_usd) 以上か？
            if not ebay_usd or ebay_usd < min_ebay_usd:
                continue
                
            # STEP 6: 利益計算
            profit, margin = calculate_net_profit(item["price"], ebay_usd, usd_jpy, ebay_fee, fx_fee, shipping_jpy)
            
            if margin >= target_margin:
                results.append({
                    "title": item["title"],
                    "mercari_price": item["price"],
                    "ebay_usd": ebay_usd,
                    "profit": profit,
                    "margin_pct": margin * 100,
                    "img_bytes": img_bytes,
                    "url": item["url"]
                })
                target_count += 1
            
            # STEP 7: 設定金額以上かつ利益条件に合致した商品が20件に達したらストップ
            if target_count >= 20:
                break
                
            progress_bar.progress(min((idx + 1) / len(extracted_candidates), 1.0))
            time.sleep(0.3)

    except Exception as e:
        st.error(f"データ通信・解析中にエラーが発生しました: {e}")

    # ==========================================
    # 6. 抽出結果の表示
    # ==========================================
    status_text.empty()
    progress_bar.empty()
    
    if results:
        st.success(f"スキャン完了！海外相場 ${min_ebay_usd} 以上を満たす【厳選 {len(results)} 件】を出力しました。")
        
        for idx, res_item in enumerate(results, 1):
            with st.container():
                st.subheader(f"【第{idx}件目】 {res_item['title']}")
                col_img, col_info = st.columns([1, 2])
                
                with col_img:
                    st.image(res_item["img_bytes"], caption="解析・PSA10認証済み画像", use_column_width=True)
                    
                with col_info:
                    c1, c2 = st.columns(2)
                    c1.metric("メルカリ仕入れ額", f"¥{res_item['mercari_price']:,}")
                    c2.metric("eBay海外落札相場", f"${res_item['ebay_usd']:,}")
                    
                    st.metric("見込み純利益 (利益率)", f"¥{res_item['profit']:,} ({res_item['margin_pct']:.1f}%)")
                    st.link_button("メルカリで購入画面を開く", res_item["url"])
                st.divider()
    else:
        st.warning(f"現在、海外相場 ${min_ebay_usd} 以上かつ目標利益率を満たす販売中PSA10商品は見つかりませんでした。条件を緩めるかキーワードを変更してください。")
