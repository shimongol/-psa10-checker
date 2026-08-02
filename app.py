import streamlit as st
import pandas as pd

# ページ基本設定
st.set_page_config(page_title="PSA10 せどり抽出ツール", layout="wide")

# ==========================================
# 簡易パスワード認証機能
# ==========================================
def check_password():
    """パスワードが正しいかチェックする関数"""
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
# メインツール画面（パスワード成功後に表示）
# ==========================================
st.title("PSA10 利益率抽出ツール")

# 🔍 差額・比較定義の明確な注記
st.info("""
**【価格差（利益）の定義】**
* **比較元（仕入れ）**: メルカリでの **PSA10 現状最低出品価格**
* **比較先（売却）**: eBay等の海外主要市場における **PSA10 直近落札平均価格**
* **利益の計算**: (海外売上 × 為替) − (eBay手数料 + 為替手数料 + 国際送料) − (メルカリ仕入れ値)
""")

# --- サイドバー・条件設定 ---
st.sidebar.header("設定パラメータ")

# 利益率スライダー
target_margin_pct = st.sidebar.slider(
    "目標の純利益率 (%)", 
    min_value=5, 
    max_value=100, 
    value=20, 
    step=5
)

# 各種コスト設定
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

# --- メイン画面：抽出ボタン ---
if st.button("🔄 リアルタイム抽出を実行", type="primary"):
    st.info(f"純利益率 **{target_margin_pct}%** 以上の商品を検索中...")

    # ※細かなカード識別（型番・レアリティ等）を含めたサンプルデータ
    sample_data = [
        {
            "name": "ギラティナV", 
            "details": "ロストアビス / SR(SA) [S11 111/100]", 
            "mercari": 110000, 
            "ebay_usd": 1350, 
            "url": "https://jp.mercari.com/"
        },
        {
            "name": "リザードン☆ (1st Ed)", 
            "details": "さいはての攻防 / 1st Edition [052/068]", 
            "mercari": 180000, 
            "ebay_usd": 1850, 
            "url": "https://jp.mercari.com/"
        },
        {
            "name": "ゲンガーVMAX", 
            "details": "ハイクラスデッキ インテレオン/ゲンガー / SA [020/019]", 
            "mercari": 60000, 
            "ebay_usd": 540, 
            "url": "https://jp.mercari.com/"
        },
        {
            "name": "ピカチュウ (プレシャスコレクターボックス)", 
            "details": "PROMO [323/S-P]", 
            "mercari": 45000, 
            "ebay_usd": 480, 
            "url": "https://jp.mercari.com/"
        },
        {
            "name": "ブラッキーVMAX", 
            "details": "イーブイヒーローズ / HR(SA) [095/069]", 
            "mercari": 240000, 
            "ebay_usd": 2800, 
            "url": "https://jp.mercari.com/"
        },
    ]

    results = []
    for item in sample_data:
        profit, margin = calculate_net_profit(item["mercari"], item["ebay_usd"])
        if margin >= target_margin:
            results.append({
                "カード名": item["name"],
                "詳細情報": item["details"],
                "メルカリ出品額 (仕入れ)": f"¥{item['mercari']:,}",
                "海外直近落札相場": f"${item['ebay_usd']:,}",
                "見込み純利益": f"¥{profit:,}",
                "純利益率": f"{margin * 100:.1f}%",
                "リンク": item["url"]
            })

    if results:
        st.success(f"{len(results)} 件の条件一致商品が見つかりました！")
        df = pd.DataFrame(results)
        
        # スマホ用カード型表示
        for _, row in df.iterrows():
            with st.container():
                st.subheader(row["カード名"])
                st.caption(f"📌 型番・仕様: {row['詳細情報']}")
                
                col1, col2 = st.columns(2)
                col1.metric("メルカリ仕入れ額", row["メルカリ出品額 (仕入れ)"])
                col2.metric("海外落札相場", row["海外直近落札相場"])
                
                st.metric("見込み純利益 (純利益率)", f"{row['見込み純利益']} ({row['純利益率']})")
                
                st.link_button("メルカリで購入画面を開く", row["リンク"])
                st.divider()
    else:
        st.warning(f"純利益率 {target_margin_pct}% 以上の商品は見つかりませんでした。")
