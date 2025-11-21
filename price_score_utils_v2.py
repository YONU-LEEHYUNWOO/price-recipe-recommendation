"""
KAMIS 일별 부류별 가격 데이터 파싱 및 점수화 (V2)
- 새 API: dailyPriceByCategoryList
- 6개 과거 시점 데이터 활용 (1일전, 1주일전, 2주일전, 1개월전, 1년전, 일평년)
- 일평년은 참고용으로만 제공, 가중치는 5개 시점에만 적용
"""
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
    
    빈 값이나 None인 경우 기본값 반환
    """
    # None이나 빈 값 처리
    if unit_str is None or pd.isna(unit_str) or unit_str == "":
        return 1.0, "개"
    
    try:
        unit_str = str(unit_str).strip().lower()
        
        # 빈 문자열 체크
        if not unit_str or unit_str == "nan":
            return 1.0, "개"
        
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
    except Exception as e:
        # 에러 발생 시 기본값 반환
        print(f"⚠️ 단위 파싱 에러: {unit_str} → 기본값 사용")
        return 1.0, "개"


# 🆕 품목명 정제 (V2: 축산물 부위 세분화)
def normalize_item_name_with_kind(item_name, kind_name=None, item_code=None):
    """
    품목명 + 품종명을 조합하여 정제 (축산물은 부위까지 표시)
    
    예시:
    - '쌀/일반계' → '쌀'
    - '사과(후지)' → '사과'
    - '소' + '안심' → '소(안심)'
    - '소' + '1등급' → '소'  # 등급은 제외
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
    
    # 🔹 축산물 부위 세분화 (item_code 4XXX 또는 9XXX)
    if kind_name and item_code:
        kind_str = str(kind_name).strip()
        code_str = str(item_code)
        
        # 축산물 코드: 4XXX (소, 돼지, 닭 등), 9XXX (가공품)
        if code_str.startswith('4') or code_str.startswith('99'):
            # 등급 키워드 제외 (1등급, 2등급, 상품, 중품 등)
            exclude_keywords = ['등급', '상품', '중품', '특', '1+', '1++', 'A', 'B', 'C']
            
            # kind_name에 등급 정보가 아닌 부위 정보가 있으면 추가
            is_grade = any(keyword in kind_str for keyword in exclude_keywords)
            
            if not is_grade and kind_str and kind_str not in ['-', '']:
                # 괄호 안 내용 제거
                kind_clean = re.sub(r"\(.*?\)", "", kind_str)
                kind_clean = re.sub(r"\[.*?\]", "", kind_clean)
                kind_clean = kind_clean.strip()
                
                if kind_clean and len(kind_clean) <= 10:  # 너무 긴 설명은 제외
                    name = f"{name}({kind_clean})"
    
    return name


# ✅ 결측치 처리 함수 (V2: 6개 시점 데이터)
def clean_missing_prices(df):
    """
    결측치 처리 전략 (V2 - 개선):
    - dpr1(당일 가격): 필수 항목, 없으면 무조건 제외
    - dpr2~dpr6(과거 가격 5개): 
      · 3개 이하 결측 → 나머지 평균으로 채우기
      · 4개 이상 결측 → 해당 품목 제외
    - dpr7(일평년): 결측이어도 OK (참고용이므로)
    """
    print(f"\n📍 결측치 처리 시작: 총 {len(df)}개 품목")
    
    # 빈 값들을 NaN으로 변환
    for col in ["dpr1", "dpr2", "dpr3", "dpr4", "dpr5", "dpr6", "dpr7"]:
        # None, 빈 문자열, "-", "[]"만 NaN으로 변환
        df[col] = df[col].replace([None, "", "-", "[]", [], {}], np.nan)
        df[col] = pd.to_numeric(df[col], errors="coerce")
    
    # 🔹 모든 가격이 0인 품목 제외 (유효하지 않은 데이터)
    all_zero_mask = (
        (df["dpr1"].fillna(0) == 0) & 
        (df["dpr2"].fillna(0) == 0) & 
        (df["dpr3"].fillna(0) == 0) & 
        (df["dpr4"].fillna(0) == 0) & 
        (df["dpr5"].fillna(0) == 0) & 
        (df["dpr6"].fillna(0) == 0)
    )
    all_zero_count = all_zero_mask.sum()
    if all_zero_count > 0:
        print(f"   ❌ 모든 가격이 0원인 품목: {all_zero_count}개 제외")
        df = df[~all_zero_mask].copy()
    
    # 🔹 0원인 가격을 NaN으로 변환 (유효하지 않은 가격으로 처리)
    for col in ["dpr1", "dpr2", "dpr3", "dpr4", "dpr5", "dpr6"]:
        df.loc[df[col] == 0, col] = np.nan

    # 🔹 dpr1(당일 가격)이 없는 경우: dpr2(1일전)를 dpr1로 사용
    dpr1_missing = df["dpr1"].isna().sum()
    if dpr1_missing > 0:
        print(f"   ⚠️ dpr1(당일가격) 결측: {dpr1_missing}개 품목")
        # dpr1이 없고 dpr2가 있으면 dpr2를 dpr1로 사용
        mask_dpr1_missing = df["dpr1"].isna()
        mask_dpr2_exists = (df["dpr2"].notna()) & (df["dpr2"] > 0)
        replace_count = (mask_dpr1_missing & mask_dpr2_exists).sum()
        if replace_count > 0:
            df.loc[mask_dpr1_missing & mask_dpr2_exists, "dpr1"] = df.loc[mask_dpr1_missing & mask_dpr2_exists, "dpr2"]
            print(f"   ✅ dpr2(1일전)를 dpr1로 대체: {replace_count}개 품목")
    
    # 🔹 dpr1이 없거나 0원인 품목은 제외
    dpr1_invalid = (df["dpr1"].isna()) | (df["dpr1"] == 0)
    invalid_count = dpr1_invalid.sum()
    if invalid_count > 0:
        print(f"   ❌ dpr1(당일가격) 없거나 0원: {invalid_count}개 품목 제외")
    df = df[~dpr1_invalid].copy()
    print(f"   ✅ 당일가격 유효한 품목: {len(df)}개 남음")
    
    # 🔹 과거 가격(dpr2~dpr6, 5개)의 결측치 개수 계산
    df["past_missing_count"] = df[["dpr2", "dpr3", "dpr4", "dpr5", "dpr6"]].isna().sum(axis=1)
    
    # 통계 출력
    print(f"   → 과거 가격 결측 0개: {(df['past_missing_count'] == 0).sum()}개")
    print(f"   → 과거 가격 결측 1개: {(df['past_missing_count'] == 1).sum()}개 (평균으로 보정)")
    print(f"   → 과거 가격 결측 2개: {(df['past_missing_count'] == 2).sum()}개 (평균으로 보정)")
    print(f"   → 과거 가격 결측 3개: {(df['past_missing_count'] == 3).sum()}개 (평균으로 보정)")
    print(f"   → 과거 가격 결측 4개 이상: {(df['past_missing_count'] >= 4).sum()}개 (제외됨)")
    
    # 🔹 과거 가격이 4개 이상 결측인 품목 제외 (2개 이상의 유효 데이터 필요)
    excluded_count = (df["past_missing_count"] >= 4).sum()
    if excluded_count > 0:
        print(f"   ❌ 과거가격 4개 이상 결측: {excluded_count}개 품목 제외")
    df = df[df["past_missing_count"] < 4].copy()
    print(f"   ✅ 과거가격 충분한 품목: {len(df)}개 남음")
    
    # 🔹 과거 가격이 1~3개 결측인 경우: 나머지의 평균으로 채우기
    for idx, row in df[df["past_missing_count"] > 0].iterrows():
        past_values = []
        for col in ["dpr2", "dpr3", "dpr4", "dpr5", "dpr6"]:
            val = row[col]
            if pd.notna(val) and val > 0:
                past_values.append(val)
        
        # 평균값 계산 (유효한 과거 가격들의 평균)
        avg_value = np.mean(past_values) if past_values else row["dpr1"]
        
        # 결측값에 평균 채우기
        for col in ["dpr2", "dpr3", "dpr4", "dpr5", "dpr6"]:
            if pd.isna(row[col]) or row[col] == 0:
                df.at[idx, col] = avg_value
    
    # 🔹 dpr7(일평년)은 결측이어도 0으로 채우기 (참고용)
    df["dpr7"] = df["dpr7"].fillna(0)
    
    # 최종 검증: dpr1~dpr6에 NaN이 남아있으면 제거
    df = df.dropna(subset=["dpr1", "dpr2", "dpr3", "dpr4", "dpr5", "dpr6"])
    
    # past_missing_count 컬럼 제거 (임시 컬럼)
    df = df.drop(columns=["past_missing_count"], errors="ignore")

    return df


# ✅ 메인 파싱 함수 (V2: 새 API용)
def parse_kamis_data_v2(raw_data, normalize_by_unit=True):
    """
    KAMIS dailyPriceByCategoryList API 응답 파싱 + 점수화 (V2)
    
    Args:
        raw_data: KAMIS API 응답 데이터
        normalize_by_unit: True면 단위당 가격으로 환산하여 중복 제거
    
    Returns:
        DataFrame: 점수화된 가격 데이터
    """
    if not raw_data or "data" not in raw_data:
        return pd.DataFrame()
    
    data = raw_data["data"]
    
    # data가 list인 경우 처리
    if isinstance(data, list):
        if len(data) > 0:
            data = data[0]
        else:
            return pd.DataFrame()
    
    # dict 타입 확인
    if not isinstance(data, dict):
        return pd.DataFrame()
    
    # error_code 확인
    if data.get("error_code") != "000":
        print(f"❌ API 에러: {data.get('error_code')}")
        return pd.DataFrame()
    
    # item 추출
    items = data.get("item", [])
    if not items:
        return pd.DataFrame()

    rows = []
    for item in items:
        # 가격 데이터 파싱 (dpr1~dpr7)
        dpr1 = safe_parse_int(item.get("dpr1"))  # 당일
        dpr2 = safe_parse_int(item.get("dpr2"))  # 1일전
        dpr3 = safe_parse_int(item.get("dpr3"))  # 1주일전
        dpr4 = safe_parse_int(item.get("dpr4"))  # 2주일전
        dpr5 = safe_parse_int(item.get("dpr5"))  # 1개월전
        dpr6 = safe_parse_int(item.get("dpr6"))  # 1년전
        dpr7 = safe_parse_int(item.get("dpr7"))  # 일평년

        unit_clean = normalize_unit(item.get("unit"))
        item_name_original = item.get("item_name", "")
        kind_name = item.get("kind_name", "")
        # 필드명 매핑: itemcode 또는 item_code 모두 지원
        item_code = item.get("item_code") or item.get("itemcode", "")
        item_name_norm = normalize_item_name_with_kind(item_name_original, kind_name, item_code)

        rows.append({
            "item_name": item_name_original,
            "item_name_normalized": item_name_norm,
            "kind_name": item.get("kind_name", ""),
            "rank": item.get("rank", ""),
            "unit": unit_clean,
            "category_code": item.get("category_code", ""),  # 부류 코드
            "category_name": item.get("category_name", ""),  # 부류명
            "dpr1": dpr1,  # 당일
            "dpr2": dpr2,  # 1일전
            "dpr3": dpr3,  # 1주일전
            "dpr4": dpr4,  # 2주일전
            "dpr5": dpr5,  # 1개월전
            "dpr6": dpr6,  # 1년전
            "dpr7": dpr7,  # 일평년 (참고용)
        })

    df = pd.DataFrame(rows)
    if df.empty:
        print("⚠️ DataFrame 생성 실패: rows가 비어있음")
        return df

    print(f"📊 초기 DataFrame: {len(df)}개 품목")

    # 🔹 결측치 보정
    df = clean_missing_prices(df)
    
    if df.empty:
        print("⚠️ 결측치 보정 후 DataFrame이 비어있음")
        return df
    
    print(f"📊 결측치 보정 후: {len(df)}개 품목 남음")

    # 🆕 단위당 가격 계산
    if normalize_by_unit:
        # 안전하게 튜플 언패킹 처리
        result_list = df["unit"].apply(extract_quantity_and_unit).tolist()
        df["quantity"] = [r[0] for r in result_list]
        df["unit_type"] = [r[1] for r in result_list]
        
        # 단위당 가격 계산
        df["dpr1_per_unit"] = df["dpr1"] / df["quantity"]  # 당일
        df["dpr2_per_unit"] = df["dpr2"] / df["quantity"]  # 1일전
        df["dpr3_per_unit"] = df["dpr3"] / df["quantity"]  # 1주일전
        df["dpr4_per_unit"] = df["dpr4"] / df["quantity"]  # 2주일전
        df["dpr5_per_unit"] = df["dpr5"] / df["quantity"]  # 1개월전
        df["dpr6_per_unit"] = df["dpr6"] / df["quantity"]  # 1년전
        df["dpr7_per_unit"] = df["dpr7"] / df["quantity"]  # 일평년
        
        # 중복 제거 (같은 품목이면 가장 작은 수량 기준)
        before_dedup = len(df)
        df = df.sort_values(["item_name_normalized", "quantity"])
        df = df.drop_duplicates(subset=["item_name_normalized"], keep="first")
        dedup_removed = before_dedup - len(df)
        if dedup_removed > 0:
            print(f"\n📍 중복 제거: {dedup_removed}개 품목 제거 (같은 품목의 다른 등급/단위)")
        print(f"   ✅ 최종 파싱된 품목: {len(df)}개\n")
        
        # 🎯 가중 평균 가격 (V2: 5개 시점만 사용, 일평년 제외)
        # 최근 가격에 더 높은 가중치 부여 (최근 1주일에 75% 집중)
        WEIGHT_1DAY = 0.40      # 1일전 (40%)
        WEIGHT_1WEEK = 0.35     # 1주일전 (35%)
        WEIGHT_2WEEKS = 0.15    # 2주일전 (15%)
        WEIGHT_1MONTH = 0.07    # 1개월전 (7%)
        WEIGHT_1YEAR = 0.03     # 1년전 (3%)
        
        df["weighted_price"] = (
            df["dpr2_per_unit"] * WEIGHT_1DAY +      # 1일전
            df["dpr3_per_unit"] * WEIGHT_1WEEK +     # 1주일전
            df["dpr4_per_unit"] * WEIGHT_2WEEKS +    # 2주일전
            df["dpr5_per_unit"] * WEIGHT_1MONTH +    # 1개월전
            df["dpr6_per_unit"] * WEIGHT_1YEAR       # 1년전
        )
        
        # 🔹 각 기간별 하락률 계산 (단위당 가격 기준)
        # 가격 하락은 음수(-), 가격 상승은 양수(+)로 표기
        # 1일전 대비
        df["drop_rate_1day"] = np.where(
            (df["dpr2_per_unit"].notna()) & (df["dpr2_per_unit"] > 0),
            ((df["dpr1_per_unit"] - df["dpr2_per_unit"]) / df["dpr2_per_unit"]) * 100,
            0
        )
        
        # 1주일전 대비
        df["drop_rate_1week"] = np.where(
            (df["dpr3_per_unit"].notna()) & (df["dpr3_per_unit"] > 0),
            ((df["dpr1_per_unit"] - df["dpr3_per_unit"]) / df["dpr3_per_unit"]) * 100,
            0
        )
        
        # 2주일전 대비
        df["drop_rate_2weeks"] = np.where(
            (df["dpr4_per_unit"].notna()) & (df["dpr4_per_unit"] > 0),
            ((df["dpr1_per_unit"] - df["dpr4_per_unit"]) / df["dpr4_per_unit"]) * 100,
            0
        )
        
        # 1개월전 대비
        df["drop_rate_1month"] = np.where(
            (df["dpr5_per_unit"].notna()) & (df["dpr5_per_unit"] > 0),
            ((df["dpr1_per_unit"] - df["dpr5_per_unit"]) / df["dpr5_per_unit"]) * 100,
            0
        )
        
        # 1년전 대비
        df["drop_rate_1year"] = np.where(
            (df["dpr6_per_unit"].notna()) & (df["dpr6_per_unit"] > 0),
            ((df["dpr1_per_unit"] - df["dpr6_per_unit"]) / df["dpr6_per_unit"]) * 100,
            0
        )
        
        # 일평년 대비 (참고용, 가중치 없음)
        df["drop_rate_vs_average"] = np.where(
            (df["dpr7_per_unit"].notna()) & (df["dpr7_per_unit"] > 0),
            ((df["dpr1_per_unit"] - df["dpr7_per_unit"]) / df["dpr7_per_unit"]) * 100,
            0
        )
        
    else:
        # 단위당 가격 환산 없이 원본 가격 사용
        # 최근 가격에 더 높은 가중치 부여 (최근 1주일에 75% 집중)
        WEIGHT_1DAY = 0.40      # 1일전 (40%)
        WEIGHT_1WEEK = 0.35     # 1주일전 (35%)
        WEIGHT_2WEEKS = 0.15    # 2주일전 (15%)
        WEIGHT_1MONTH = 0.07    # 1개월전 (7%)
        WEIGHT_1YEAR = 0.03     # 1년전 (3%)
        
        df["weighted_price"] = (
            df["dpr2"] * WEIGHT_1DAY +      # 1일전
            df["dpr3"] * WEIGHT_1WEEK +     # 1주일전
            df["dpr4"] * WEIGHT_2WEEKS +    # 2주일전
            df["dpr5"] * WEIGHT_1MONTH +    # 1개월전
            df["dpr6"] * WEIGHT_1YEAR       # 1년전
        )
        
        # 각 기간별 하락률 계산
        # 가격 하락은 음수(-), 가격 상승은 양수(+)로 표기
        df["drop_rate_1day"] = np.where(
            (df["dpr2"].notna()) & (df["dpr2"] > 0),
            ((df["dpr1"] - df["dpr2"]) / df["dpr2"]) * 100,
            0
        )
        
        df["drop_rate_1week"] = np.where(
            (df["dpr3"].notna()) & (df["dpr3"] > 0),
            ((df["dpr1"] - df["dpr3"]) / df["dpr3"]) * 100,
            0
        )
        
        df["drop_rate_2weeks"] = np.where(
            (df["dpr4"].notna()) & (df["dpr4"] > 0),
            ((df["dpr1"] - df["dpr4"]) / df["dpr4"]) * 100,
            0
        )
        
        df["drop_rate_1month"] = np.where(
            (df["dpr5"].notna()) & (df["dpr5"] > 0),
            ((df["dpr1"] - df["dpr5"]) / df["dpr5"]) * 100,
            0
        )
        
        df["drop_rate_1year"] = np.where(
            (df["dpr6"].notna()) & (df["dpr6"] > 0),
            ((df["dpr1"] - df["dpr6"]) / df["dpr6"]) * 100,
            0
        )
        
        df["drop_rate_vs_average"] = np.where(
            (df["dpr7"].notna()) & (df["dpr7"] > 0),
            ((df["dpr1"] - df["dpr7"]) / df["dpr7"]) * 100,
            0
        )

    # 🔹 가중치 적용한 종합 하락률 계산 (V2: 5개 시점만)
    # 최근 가격에 더 높은 가중치 부여 (최근 1주일에 75% 집중)
    WEIGHT_1DAY = 0.40      # 1일전 (40%)
    WEIGHT_1WEEK = 0.35     # 1주일전 (35%)
    WEIGHT_2WEEKS = 0.15    # 2주일전 (15%)
    WEIGHT_1MONTH = 0.07    # 1개월전 (7%)
    WEIGHT_1YEAR = 0.03     # 1년전 (3%)
    
    df["weighted_drop_rate"] = (
        df["drop_rate_1day"] * WEIGHT_1DAY +
        df["drop_rate_1week"] * WEIGHT_1WEEK +
        df["drop_rate_2weeks"] * WEIGHT_2WEEKS +
        df["drop_rate_1month"] * WEIGHT_1MONTH +
        df["drop_rate_1year"] * WEIGHT_1YEAR
    )

    # 🔹 최종 점수 계산
    # weighted_drop_rate가 이제 음수(가격 하락)이므로, -1을 곱해서 양수로 전환
    # 가격이 많이 떨어질수록 높은 점수를 받도록
    df["score_raw"] = (
        (-df["weighted_drop_rate"]) *
        np.log1p(1_000_000 / df["weighted_price"].clip(lower=1))
    )

    # 🔹 점수 정규화 (0 ~ 100)
    # 점수가 높을수록 가격 하락폭이 크고, 구매하기 좋은 품목
    max_abs = max(abs(df["score_raw"].min()), abs(df["score_raw"].max()))
    if max_abs == 0:
        df["score"] = 0
    else:
        df["score"] = (df["score_raw"] / max_abs) * 100

    # 🔹 마무리 정리
    df = df.replace([np.inf, -np.inf], np.nan).fillna(0)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    
    # 반올림 처리
    df["weighted_price"] = df["weighted_price"].round(0)
    df["drop_rate_1day"] = df["drop_rate_1day"].round(2)
    df["drop_rate_1week"] = df["drop_rate_1week"].round(2)
    df["drop_rate_2weeks"] = df["drop_rate_2weeks"].round(2)
    df["drop_rate_1month"] = df["drop_rate_1month"].round(2)
    df["drop_rate_1year"] = df["drop_rate_1year"].round(2)
    df["drop_rate_vs_average"] = df["drop_rate_vs_average"].round(2)
    df["weighted_drop_rate"] = df["weighted_drop_rate"].round(2)
    df["score"] = df["score"].round(1)
    
    # 🔹 컬럼 이름 한글화
    df = df.rename(columns={
        "item_name": "품목명(원본)",
        "item_name_normalized": "품목명(정제)",
        "kind_name": "품종명",
        "rank": "등급",
        "unit": "단위",
        "category_code": "부류코드",
        "category_name": "부류명",
        "dpr1": "당일가격",
        "dpr2": "1일전가격",
        "dpr3": "1주일전가격",
        "dpr4": "2주일전가격",
        "dpr5": "1개월전가격",
        "dpr6": "1년전가격",
        "dpr7": "일평년가격",
        "weighted_price": "가중평균가격",
        "drop_rate_1day": "1일전대비하락률(%)",
        "drop_rate_1week": "1주일전대비하락률(%)",
        "drop_rate_2weeks": "2주일전대비하락률(%)",
        "drop_rate_1month": "1개월전대비하락률(%)",
        "drop_rate_1year": "1년전대비하락률(%)",
        "drop_rate_vs_average": "일평년대비하락률(%)",
        "weighted_drop_rate": "종합하락률(%)",
        "score": "추천점수(0-100)"
    })

    return df

