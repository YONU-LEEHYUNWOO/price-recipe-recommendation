"""
KAMIS API 실제 응답값 vs 파싱된 값 비교 + 점수화 결과 저장
개선 기능:
- 결측치 처리 통계 출력
- 단위 통일 및 중복 제거 결과 확인
- 가격 하락 상위 10개 품목 출력
"""
import sys
import os
import requests
import pandas as pd

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from price_score_utils import parse_kamis_data  # 우리가 만든 함수

# -----------------------------------------------
# 🔹 KAMIS 6번 API 호출
# -----------------------------------------------
def get_kamis_raw():
    """KAMIS API에서 가격 데이터 가져오기"""
    url = "http://www.kamis.or.kr/service/price/xml.do"
    params = {
        "action": "dailySalesList",
        "p_cert_key": "test",
        "p_cert_id": "test",
        "p_returntype": "json"
    }

    try:
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print("API 오류:", e)
        return {}


# -----------------------------------------------
# 🔹 결측치 통계 출력
# -----------------------------------------------
def print_missing_stats(raw_data):
    """RAW 데이터의 결측치 통계 출력"""
    if not raw_data or "price" not in raw_data:
        return
    
    items = raw_data["price"]
    total = len(items)
    
    missing_stats = {
        "dpr1": 0,
        "dpr2": 0,
        "dpr3": 0,
        "dpr4": 0
    }
    
    for item in items:
        for field in missing_stats.keys():
            value = item.get(field)
            if not value or value in ["-", "", "[]", []]:
                missing_stats[field] += 1
    
    print("\n📊 RAW 데이터 결측치 통계:")
    print(f"   총 품목 수: {total}")
    for field, count in missing_stats.items():
        rate = (count / total * 100) if total > 0 else 0
        print(f"   {field} 결측: {count}개 ({rate:.1f}%)")


# -----------------------------------------------
# 🔹 실행 및 비교
# -----------------------------------------------
def compare_raw_and_parsed():
    print("=" * 60)
    print("🔍 KAMIS 가격 데이터 분석 및 점수화 테스트")
    print("=" * 60)
    
    print("\n📌 1) RAW API 호출 중…")
    raw = get_kamis_raw()

    if not raw or "price" not in raw:
        print("❌ API에서 price 항목을 찾지 못했습니다!")
        return

    raw_count = len(raw['price'])
    print(f" → RAW 품목 수: {raw_count}개")
    
    # 결측치 통계
    print_missing_stats(raw)

    print("\n📌 2) 파싱 함수 실행 중 (단위 통일 모드)…")
    print("\n   [결측치 처리 중...]")
    print("   ※ dpr1(당일) 필수, dpr2/dpr3/dpr4(과거) 중 1개만 결측 허용")
    df_parsed = parse_kamis_data(raw, normalize_by_unit=True)
    parsed_count = len(df_parsed)
    print(f"\n   [최종 결과]")
    print(f" → PARSED 품목 수: {parsed_count}개")
    print(f" → 제거된 품목: {raw_count - parsed_count}개 (dpr1 결측 or 과거 2개↑ 결측 or 중복)")
    
    if not df_parsed.empty:
        # 컬럼 정보
        print(f"\n📋 생성된 컬럼 ({len(df_parsed.columns)}개):")
        for col in df_parsed.columns:
            print(f"   - {col}")
        
        # 가격 하락 상위 10개
        print("\n🏆 가격 하락 상위 10개 품목:")
        print("-" * 90)
        print(f"{'순위':^4} {'품목명':^12} {'단위':^8} {'점수':^6} {'종합하락률':^8} "
              f"{'전날↓':^6} {'한달↓':^6} {'1년↓':^6} {'가격':^10}")
        print("-" * 90)
        top_10 = df_parsed.head(10)
        for idx, row in top_10.iterrows():
            print(f"{idx+1:2d}위 {row['품목명(정제)']:10s} ({row['단위']:6s}) "
                  f"점수:{row['추천점수(0-100)']:5.1f} "
                  f"종합:{row['종합하락률(%)']:5.1f}% "
                  f"[{row['전날대비하락률(%)']:4.1f}% "
                  f"{row['한달전대비하락률(%)']:4.1f}% "
                  f"{row['1년전대비하락률(%)']:4.1f}%] "
                  f"{row['가중평균가격']:>7,.0f}원")

    # ✅ 결과 저장 (가중치, 점수 포함)
    os.makedirs("data", exist_ok=True)
    output_file = "data/kamis_parsed_with_scores.xlsx"
    
    # 파일이 열려있으면 삭제 후 재시도
    try:
        if os.path.exists(output_file):
            os.remove(output_file)
    except:
        pass
    
    try:
        df_parsed.to_excel(output_file, index=False)
        print("\n" + "=" * 60)
        print("✅ 결과 저장 완료!")
        print(f"📁 파일: {output_file}")
        print("=" * 60)
    except PermissionError:
        print("\n" + "=" * 60)
        print("⚠️  엑셀 파일이 열려있어 저장할 수 없습니다.")
        print(f"📁 파일을 닫고 다시 실행해주세요: {output_file}")
        print("=" * 60)


# -----------------------------------------------
# ✅ 실행
# -----------------------------------------------
if __name__ == "__main__":
    compare_raw_and_parsed()


