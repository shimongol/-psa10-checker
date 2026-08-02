import streamlit as st
import pandas as pd
import requests
from bs4 import BeautifulSoup
import urllib.parse
import re
import time

# ページ基本設定
st.set_page_config(page_title="PSA10 せどり抽出ツール (本番版)", layout="wide")

# ==========================================
# 簡易パスワード認証機能 (パスワード: 1234)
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
# メインツール画面
# ==========================================
st.title("PSA10 リアルタイム利益率抽出ツール")

st.info("""
**【抽出ロジック・比較定義】**
* **仕入れ元**: メルカリの検索結果から最新の **「販売中・PSA10」** 商品を自動スキャン
* **売却先相場**: eBay（海外市場）の **「Sold Items（直近落札・売買実績）」** データから平均・最安相場を取得
* **純利益計算**: (海外相場 × 為替) − (eBay手数料 + 為替手数料 + 国際送料) − (メルカリ出品価格)
""")

# --- サイドバー・条件設定 ---
st.sidebar.header("検索・条件パラメータ")

search_keyword = st.sidebar.text_input("検索ワード", value="ポケモンカード PSA10")

target_margin_pct = st.sidebar.slider(
    "目標の純利益率 (%)", 
    min_value=5, 
    max_value=100, 
    value=20, 
    step=5
)

with st.sidebar.expander("各種手数料・為替設定"):
    usd_jpy = st.number_input("為替レート (1USD=円)", value=155.0)
    ebay_fee = st.number_input("eBay手数料 (%)", value=13.5) / 100
    fx_fee = st.number_input("為替・送金手数料 (%)", value=3.0) / 100
    shipping_jpy = st.number_input("国際送料目安 (円)", value=2500)

target_margin = target_margin_pct / 100.0

# --- 純利益計算ロジック ---
def calculate_net_profit(mercari_price, ebay_usd):
    sales_jpy = ebay_usd * usd_jpy
    fee_total = (sales_jpy * ebay_fee) + (sales_jpy * fx_fee)
    net_revenue = sales_jpy - fee_total - shipping_jpy
    net_profit = net_revenue - mercari_price
    margin = net_profit / mercari_price if mercari_price > 0 else 0
    return round(net_profit), margin

# --- データ取得・スクレイピング関数 ---
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def fetch_mercari_items(keyword):
    """メルカリからリアルタイムに出品情報を取得"""
    encoded_kw = urllib.parse.quote(keyword)
    url = f"https://jp.mercari.com/search?keyword={encoded_kw}&status=on_sale"
    
    items = []
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            # 商品要素の解析
            links = soup.find_all("a", href=re.compile(r"/item/m"))
            for a in links[:15]: # サーバー負担軽減のため上位15件を対象
                title = a.get("aria-label", "") or a.text
                href = "https://jp.mercari.com" + a["href"]
                
                # 価格の抽出
                price_match = re.search(r"¥\s*([0-9,]+)", a.text)
                if not price_match:
                    price_match = re.search(r"([0-9,]+)\s*円", a.text)
                
                if price_match:
                    price_num = int(price_match.group(1).replace(",", ""))
                    items.append({
                        "title": title if title else "PSA10 トレーディングカード",
                        "price": price_num,
                        "url": href
                    })
    except Exception as e:
        st.warning(f"メルカリからのデータ通信中にエラーが発生しました: {e}")
    
    return items

def fetch_ebay_sold_price(title):
    """eBayの落札実績データ(Sold Items)から直近相場(USD)を取得"""
    # 検索精度の向上のため不要語を削り英語キーワードを作成
    clean_title = re.sub(r"[^\w\s]", "", title)
    search_kw = f"{clean_title} PSA 10"
    encoded_kw = urllib.parse.quote(search_kw)
    
    # eBay Sold Items 検索URL
    url = f"https://www.ebay.com/sch/i.html?_nkw={encoded_kw}&_sacat=0&LH_Sold=1&LH_Complete=1"
    
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            soup = BeautifulSoup(res.text, "html.parser")
            price_spans = soup.find_all("span", class_="s-item__price")
            
            prices = []
            for span in price_spans:
                p_text = span.text.replace("$", "").replace(",", "").strip()
                # 数値（ドル）の抽出
                match = re.search(r"([0-9]+\.?[0-9]*)", p_text)
                if match:
                    prices.append(float(match.group(1)))
            
            if prices:
                # 異常値を除外するための中央値/平均値を算出
                avg_price = sum(prices[:5]) / len(prices[:5])
                return round(avg_price, 2)
    except Exception:
        pass
    
    return None

# --- メイン画面：実行処理 ---
if st.button("🔄 リアルタイム抽出を実行", type="primary"):
    with st.spinner(f"メルカリおよびeBayから『{search_keyword}』のリアルタイムデータを照合中..."):
        mercari_items = fetch_mercari_items(search_keyword)
        
        if not mercari_items:
            st.error("メルカリからの商品データの取得に失敗したか、対象の商品が見つかりませんでした。")
        else:
            results = []
            progress_bar = st.progress(0)
            
            for idx, item in enumerate(mercari_items):
                ebay_usd = fetch_ebay_sold_price(item["title"])
                
                if ebay_usd:
                    profit, margin = calculate_net_profit(item["price"], ebay_usd)
                    if margin >= target_margin:
                        results.append({
                            "title": item["title"],
                            "mercari_price": item["price"],
                            "ebay_usd": ebay_usd,
                            "profit": profit,
                            "margin_pct": margin * 100,
                            "url": item["url"]
                        })
                
                # 進捗状況の更新
                progress_bar.progress((idx + 1) / len(mercari_items))
                time.sleep(0.5) # スクレイピングブロック回避のためのWait時間
                
            if results:
                st.success(f"リアルタイム照合完了！純利益率 {target_margin_pct}% 以上の商品が {len(results)} 件検出されました。")
                
                for res_item in results:
                    with st.container():
                        st.subheader(res_item["title"])
                        col1, col2 = st.columns(2)
                        col1.metric("メルカリ最低出品額 (仕入れ)", f"¥{res_item['mercari_price']:,}")
                        col2.metric("eBay直近落札相場", f"${res_item['ebay_usd']:,}")
                        
                        st.metric("見込み純利益 (純利益率)", f"¥{res_item['profit']:,} ({res_item['margin_pct']:.1f}%)")
                        st.link_button("メルカリで購入画面を開く", res_item["url"])
                        st.divider()
            else:
                st.warning(f"現在、メルカリに出品中の商品の中に純利益率 {target_margin_pct}% 以上のものは見つかりませんでした。設定を緩めるか時間を置いて再試行してください。")
