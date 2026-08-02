import streamlit as st
import cv2
import numpy as np
import easyocr
import requests

# 1. 完全無料のOCRリーダー（日本語・英語対応）を初期化
@st.cache_resource
def load_ocr():
    # 軽量・完全無料のオープンソースOCR
    return easyocr.Reader(['en', 'ja'], gpu=False)

reader = load_ocr()

# 2. SOLD OUT（売り切れ）画像の自動スキップ関数（OpenCV使用）
def is_sold_out(image_bytes):
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return False
    
    # 画像の色空間をHSVに変換し、メルカリのSOLD赤帯（赤色）を検出
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    lower_red1 = np.array([0, 100, 100])
    upper_red1 = np.array([10, 255, 255])
    lower_red2 = np.array([160, 100, 100])
    upper_red2 = np.array([180, 255, 255])
    
    mask = cv2.inRange(hsv, lower_red1, upper_red1) + cv2.inRange(hsv, lower_red2, upper_red2)
    
    # 画像左上（SOLDマークの位置）の赤色領域の割合を計測
    height, width, _ = img.shape
    top_left = mask[0:int(height*0.35), 0:int(width*0.35)]
    red_ratio = np.sum(top_left > 0) / top_left.size
    
    # 赤色割合が15%以上なら「SOLD OUT」と判定して除外
    return red_ratio > 0.15

# 3. PSA10ラベルの自動読み取り関数（EasyOCR使用）
def analyze_psa_label(image_bytes):
    # 画像から文字を抽出
    results = reader.readtext(image_bytes)
    text_combined = " ".join([text[1] for text in results])
    
    # 画像内に「10」かつ「GEM」または「PSA」が含まれているか判定
    is_psa10 = "10" in text_combined and ("GEM" in text_combined or "PSA" in text_combined)
    return is_psa10, text_combined
