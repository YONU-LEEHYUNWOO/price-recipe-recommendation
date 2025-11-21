import pandas as pd
import numpy as np
import re


# ✅ 안전한 숫자 변환
def safe_parse_int(value):
    """문자열 또는 리스트형 가격을 안전하게 숫자로 변환"""
    if value in [None, "", "-", "[]", [], {}, "nan"]:
        return None
    if isinstance(value, (list, dict)):
        return None
    try:
        s = str(value).replace(",", "").strip()
        if not s or not re.search(r"\d", s):
            return None
        return int(re.findall(r"\d+", s)[0])
    except:
        return None


# ✅ 단위 정제 함수
def normalize_unit(unit_value):
    """예: '10kg(그물망 3포기)' → '10kg' / '개'만 있을 경우 '1개'로"""
    unit = str(unit_value).strip()
    if not unit or unit == "[]":
        return "1개"

    # 괄호 안 설명 제거
    unit = re.sub(r"\(.*?\)", "", unit).strip()

    # 숫자 없는 단위면 기본값 추가
    if not re.search(r"\d", unit):
        if "kg" in unit:
            unit = "1kg"
        elif "개" in unit:
            unit = "1개"
        elif "마리" in unit:
            unit = "1마리"
        elif "포기" in unit:
            unit = "1포기"
    return unit


# 🆕 단위에서 수량과 단위명 추출
def extract_quantity_and_unit(unit_str):
    """
    '10kg' → (10.0, 'kg')
    '1개' → (1.0, '개')
    '500g' → (0.5, 'kg')  # g를 kg로 변환
    """
    unit_str = str(unit_str).strip().lower()
    
    # 숫자 추출
    match = re.search(r"(\d+\.?\d*)", unit_str)
    quantity = float(match.group(1)) if match else 1.0
    
    # 단위명 추출
    if "kg" in unit_str:
        unit_type = "kg"
    elif "g" in unit_str and "kg" not in unit_str:
        # g를 kg로 변환
        unit_type = "kg"
        quantity = quantity / 1000
    elif "개" in unit_str:
        unit_type = "개"
    elif "마리" in unit_str:
        unit_type = "마리"
    elif "포기" in unit_str:
        unit_type = "포기"
    elif "봉" in unit_str:
        unit_type = "봉"
    else:
        unit_type = "개"  # 기본값
    
    return quantity, unit_type


# 🆕 품목명 정제 (단순 버전 - 슬래시 뒤 제거)
def normalize_item_name(item_name):
    """
    '쌀/일반계' → '쌀'
    '사과(후지)' → '사과'
    '대파(1kg)' → '대파'
    """
    if not item_name:
        return ""
    
    name = str(item_name).strip()
    
    # 괄호 안 내용 제거
    name = re.sub(r"\(.*?\)", "", name)
    name = re.sub(r"\[.*?\]", "", name)
    
    # 슬래시 뒤 등급 정보 제거
    name = name.split("/")[0].strip()
    
    # 공백 정리
    name = " ".join(name.split())
    
    return name


# ✅ 결측치 처리 함수 (당일 가격 필수, 과거 가격만 보정)
def clean_missing_prices(df):
    """
    결측치 처리 전략:
    - dpr1(당일 가격): 필수 항목, 없으면 무조건 제외
    - dpr2/dpr3/dpr4(과거 가격): 이 3개 중에서만 결측치 처리
      1. 1개 결측 → 나머지 2개 가격의 평균으로 채우기
      2. 2개 이상 결측 → 해당 품목 제외
    """
    # 빈 값들을 NaN으로 변환
    for col in ["dpr1", "dpr2", "dpr3", "dpr4"]:
        df[col] = df[col].replace(["[]", "", "-", "0", 0], np.nan)
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # 🔹 dpr1(당일 가격)이 없는 품목은 무조건 제외
    dpr1_missing = df["dpr1"].isna().sum()
    if dpr1_missing > 0:
        print(f"   → dpr1(당일가격) 결측: {dpr1_missing}개 (제외됨)")
    df = df[df["dpr1"].notna()].copy()
    
    # 🔹 과거 가격(dpr2, dpr3, dpr4)의 결측치 개수 계산
    df["past_missing_count"] = df[["dpr2", "dpr3", "dpr4"]].isna().sum(axis=1)
    
    # 통계 출력
    print(f"   → 과거 가격 결측 0개: {(df['past_missing_count'] == 0).sum()}개")
    print(f"   → 과거 가격 결측 1개: {(df['past_missing_count'] == 1).sum()}개 (평균으로 보정)")
    print(f"   → 과거 가격 결측 2개 이상: {(df['past_missing_count'] >= 2).sum()}개 (제외됨)")
    
    # 🔹 과거 가격이 2개 이상 결측인 품목 제외
    df = df[df["past_missing_count"] < 2].copy()
    
    # 🔹 과거 가격이 1개만 결측인 경우: 나머지 2개의 평균으로 채우기
    for idx, row in df[df["past_missing_count"] == 1].iterrows():
        past_values = []
        for col in ["dpr2", "dpr3", "dpr4"]:
            val = row[col]
            if pd.notna(val) and val > 0:
                past_values.append(val)
        
        # 평균값 계산 (나머지 2개의 평균)
        avg_value = np.mean(past_values) if past_values else row["dpr1"]
        
        # 결측값에 평균 채우기
        for col in ["dpr2", "dpr3", "dpr4"]:
            if pd.isna(row[col]) or row[col] == 0:
                df.at[idx, col] = avg_value
    
    # 최종 검증: 아직 NaN이 남아있으면 제거
    df = df.dropna(subset=["dpr1", "dpr2", "dpr3", "dpr4"])
    
    # past_missing_count 컬럼 제거 (임시 컬럼)
    df = df.drop(columns=["past_missing_count"], errors="ignore")

    return df


# ✅ 메인 파싱 함수 (개선 버전: 단위 통일 + 중복 제거)
def parse_kamis_data(raw, normalize_by_unit=True):
    """
    KAMIS(6번 API) 응답 파싱 + 단위 정제 + 결측치 처리 + 점수화
    
    Args:
        raw: KAMIS API 응답 데이터
        normalize_by_unit: True면 단위당 가격으로 환산하여 중복 제거
    """
    if not raw or "price" not in raw:
        return pd.DataFrame()

    rows = []
    for item in raw["price"]:
        dpr1 = safe_parse_int(item.get("dpr1"))
        dpr2 = safe_parse_int(item.get("dpr2"))
        dpr3 = safe_parse_int(item.get("dpr3"))
        dpr4 = safe_parse_int(item.get("dpr4"))

        unit_clean = normalize_unit(item.get("unit"))
        item_name_original = item.get("item_name") or item.get("productName")
        item_name_norm = normalize_item_name(item_name_original)

        rows.append({
            "item_name": item_name_original,
            "item_name_normalized": item_name_norm,
            "unit": unit_clean,
            "raw_dpr1": item.get("dpr1"),
            "raw_dpr2": item.get("dpr2"),
            "raw_dpr3": item.get("dpr3"),
            "raw_dpr4": item.get("dpr4"),
            "dpr1": dpr1,
            "dpr2": dpr2,
            "dpr3": dpr3,
            "dpr4": dpr4,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    # 🔹 결측치 보정
    df = clean_missing_prices(df)

    # 🆕 단위당 가격 계산 (예: 쌀 20kg → 1kg당 가격)
    if normalize_by_unit:
        df["quantity"], df["unit_type"] = zip(*df["unit"].apply(extract_quantity_and_unit))
        
        # 단위당 가격 계산
        df["dpr1_per_unit"] = df["dpr1"] / df["quantity"]  # 당일 단위가격
        df["dpr2_per_unit"] = df["dpr2"] / df["quantity"]  # 전날 단위가격
        df["dpr3_per_unit"] = df["dpr3"] / df["quantity"]  # 한달전 단위가격
        df["dpr4_per_unit"] = df["dpr4"] / df["quantity"]  # 1년전 단위가격
        
        # 🆕 같은 품목이면 단위 상관없이 가장 작은 수량 기준으로 중복 제거
        # (예: 단감 10개 vs 단감 10kg → 10개를 선택)
        # (예: 쌀 10kg vs 쌀 20kg → 10kg를 선택)
        df = df.sort_values(["item_name_normalized", "quantity"])
        df = df.drop_duplicates(subset=["item_name_normalized"], keep="first")
        
        # 가중 평균 가격 (참고용)
        df["weighted_price"] = (
            df["dpr1_per_unit"] * 0.6 +
            df["dpr2_per_unit"] * 0.25 +
            df["dpr3_per_unit"] * 0.1 +
            df["dpr4_per_unit"] * 0.05
        )
        
        # 🔹 각 기간별 하락률 계산 (단위당 가격 기준)
        # 전날 대비 하락률 (가중치: 높음)
        df["drop_rate_1day"] = np.where(
            (df["dpr2_per_unit"].notna()) & (df["dpr2_per_unit"] > 0),
            ((df["dpr2_per_unit"] - df["dpr1_per_unit"]) / df["dpr2_per_unit"]) * 100,
            0
        )
        
        # 한달전 대비 하락률 (가중치: 중간)
        df["drop_rate_30days"] = np.where(
            (df["dpr3_per_unit"].notna()) & (df["dpr3_per_unit"] > 0),
            ((df["dpr3_per_unit"] - df["dpr1_per_unit"]) / df["dpr3_per_unit"]) * 100,
            0
        )
        
        # 1년전 대비 하락률 (가중치: 낮음)
        df["drop_rate_1year"] = np.where(
            (df["dpr4_per_unit"].notna()) & (df["dpr4_per_unit"] > 0),
            ((df["dpr4_per_unit"] - df["dpr1_per_unit"]) / df["dpr4_per_unit"]) * 100,
            0
        )
    else:
        # 단위당 가격 환산 없이 원본 가격 사용
        df["weighted_price"] = (
            df["dpr1"] * 0.6 +
            df["dpr2"] * 0.25 +
            df["dpr3"] * 0.1 +
            df["dpr4"] * 0.05
        )
        
        # 각 기간별 하락률 계산
        df["drop_rate_1day"] = np.where(
            (df["dpr2"].notna()) & (df["dpr2"] > 0),
            ((df["dpr2"] - df["dpr1"]) / df["dpr2"]) * 100,
            0
        )
        
        df["drop_rate_30days"] = np.where(
            (df["dpr3"].notna()) & (df["dpr3"] > 0),
            ((df["dpr3"] - df["dpr1"]) / df["dpr3"]) * 100,
            0
        )
        
        df["drop_rate_1year"] = np.where(
            (df["dpr4"].notna()) & (df["dpr4"] > 0),
            ((df["dpr4"] - df["dpr1"]) / df["dpr4"]) * 100,
            0
        )

    # 🔹 상승도 마이너스 점수로 반영 (가격 상승 경고 기능)
    # 하락: 양수, 상승: 음수
    # 이전 방식(max(0, x))은 상승을 0으로 처리했지만,
    # 이제는 상승 품목도 마이너스 점수로 표시하여 구매 주의 경고 제공

    # 🔹 가중치 적용한 종합 하락률 계산
    # 전날(70%) > 한달전(20%) > 1년전(10%)
    WEIGHT_1DAY = 0.7    # 전날 가중치 (매우 높음)
    WEIGHT_30DAYS = 0.2  # 한달전 가중치 (중간)
    WEIGHT_1YEAR = 0.1   # 1년전 가중치 (낮음)
    
    df["weighted_drop_rate"] = (
        df["drop_rate_1day"] * WEIGHT_1DAY +
        df["drop_rate_30days"] * WEIGHT_30DAYS +
        df["drop_rate_1year"] * WEIGHT_1YEAR
    )

    # 🔹 최종 점수 계산 (가중 하락률 × 가격 효율성)
    # 하락률이 높을수록, 가격이 저렴할수록 점수 높음
    df["score_raw"] = (
        df["weighted_drop_rate"] *
        np.log1p(1_000_000 / df["weighted_price"].clip(lower=1))
    )

    # 🔹 점수 정규화 (-100 ~ +100, 중앙 기준)
    # 양수(하락) = 추천, 음수(상승) = 비추천, 0 = 변동 없음
    max_abs = max(abs(df["score_raw"].min()), abs(df["score_raw"].max()))
    if max_abs == 0:
        df["score"] = 0
    else:
        df["score"] = (df["score_raw"] / max_abs) * 100
    
    # 점수 범위:
    # +100: 최대 하락 (강력 추천)
    # 0: 변동 없음
    # -100: 최대 상승 (구매 비추천)

    # 🔹 마무리 정리
    df = df.replace([np.inf, -np.inf], np.nan).fillna(0)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    
    # 반올림 처리
    df["weighted_price"] = df["weighted_price"].round(2)
    df["drop_rate_1day"] = df["drop_rate_1day"].round(2)
    df["drop_rate_30days"] = df["drop_rate_30days"].round(2)
    df["drop_rate_1year"] = df["drop_rate_1year"].round(2)
    df["weighted_drop_rate"] = df["weighted_drop_rate"].round(2)
    df["score"] = df["score"].round(2)
    
    # 🔹 컬럼 이름에 한글 설명 추가 (출력용)
    df = df.rename(columns={
        "item_name": "품목명(원본)",
        "item_name_normalized": "품목명(정제)",
        "unit": "단위",
        "dpr1": "당일가격",
        "dpr2": "전날가격",
        "dpr3": "한달전가격",
        "dpr4": "1년전가격",
        "weighted_price": "가중평균가격",
        "drop_rate_1day": "전날대비하락률(%)",
        "drop_rate_30days": "한달전대비하락률(%)",
        "drop_rate_1year": "1년전대비하락률(%)",
        "weighted_drop_rate": "종합하락률(%)",
        "score": "추천점수(-100~+100)"
    })

    return df
