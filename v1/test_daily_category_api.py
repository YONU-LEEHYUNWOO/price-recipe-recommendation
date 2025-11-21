"""
KAMIS 일별 부류별 도소매가격정보 API 테스트
API: dailyPriceByCategoryList
목적: RAW 데이터를 엑셀로 저장하여 데이터 구조 확인
"""
import requests
import pandas as pd
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import os


# -----------------------------------------------
# 🔹 KAMIS 일별 부류별 도소매가격정보 API 호출
# -----------------------------------------------
def get_daily_category_data(regday=None, category_code="200", country_code="1101", product_cls_code="02"):
    """
    일별 부류별 도소매가격정보 가져오기
    
    Parameters:
    - regday: 조회 날짜 (YYYY-MM-DD 형식, 기본값: 오늘)
    - category_code: 부류 코드 (100:식량작물, 200:채소류, 300:특용작물, 400:과일류, 500:축산물, 600:수산물)
    - country_code: 지역 코드 (1101:서울, 2100:부산, 2200:대구, 2300:인천, 2401:광주, 2501:대전, 등)
    - product_cls_code: 상품 구분 코드 (01:소매, 02:도매, default:02)
    """
    # 기본 날짜: 오늘
    if regday is None:
        regday = datetime.now().strftime("%Y-%m-%d")
    
    url = "http://www.kamis.or.kr/service/price/xml.do"
    
    # JSON으로 받기 (공식 파라미터명 사용)
    params = {
        "action": "dailyPriceByCategoryList",
        "p_cert_key": "test",  # 실제로는 발급받은 인증키 사용
        "p_cert_id": "test",    # 실제로는 발급받은 인증ID 사용
        "p_returntype": "json",
        "p_product_cls_code": product_cls_code,
        "p_country_code": country_code,
        "p_regday": regday,
        "p_convert_kg_yn": "N",
        "p_item_category_code": category_code  # ✅ 수정: p_category_code → p_item_category_code
    }
    
    print(f"\n📡 API 호출 중...")
    print(f"   URL: {url}")
    print(f"   날짜: {regday}")
    print(f"   부류 코드: {category_code} (100:식량작물, 200:채소류, 300:특용작물, 400:과일류, 500:축산물, 600:수산물)")
    print(f"   지역 코드: {country_code} (1101:서울, 2100:부산, 2200:대구, 등)")
    print(f"   상품 구분: {product_cls_code} (01:소매, 02:도매)")
    
    try:
        r = requests.get(url, params=params, timeout=10)
        r.raise_for_status()
        
        # JSON 응답
        data = r.json()
        return data, params
    except Exception as e:
        print(f"❌ API 오류: {e}")
        return None, params


# -----------------------------------------------
# 🔹 RAW 데이터 구조 분석
# -----------------------------------------------
def analyze_raw_data(raw_data):
    """RAW 데이터 구조 분석 및 출력"""
    if not raw_data:
        print("❌ 데이터가 없습니다.")
        return
    
    print("\n" + "=" * 80)
    print("📊 RAW 데이터 구조 분석")
    print("=" * 80)
    
    # 최상위 키 출력
    print("\n🔹 최상위 키:")
    for key in raw_data.keys():
        print(f"   - {key}")
    
    # condition 확인
    if "condition" in raw_data:
        print("\n🔹 condition 내용:")
        condition = raw_data["condition"]
        if isinstance(condition, list) and len(condition) > 0:
            for key, value in condition[0].items():
                print(f"   - {key}: {value}")
    
    # data 확인
    if "data" in raw_data:
        data = raw_data["data"]
        
        # data가 list인 경우 처리
        if isinstance(data, list):
            print(f"\n🔹 data는 list 타입입니다. (길이: {len(data)})")
            if len(data) > 0:
                data = data[0]  # 첫 번째 요소를 사용
                print(f"   → 첫 번째 요소를 사용합니다.")
            else:
                print("   ⚠️  data가 빈 리스트입니다.")
                return
        
        # dict 타입 확인
        if isinstance(data, dict):
            # error_code 확인
            if "error_code" in data:
                print(f"\n🔹 에러 코드: {data['error_code']}")
                if data['error_code'] != '000':
                    print(f"   ⚠️  정상 응답이 아닙니다! (000이 정상)")
            
            # item 확인
            if "item" in data:
                items = data["item"]
                if isinstance(items, list):
                    print(f"\n🔹 총 품목 수: {len(items)}개")
                    
                    # 첫 번째 아이템의 구조 출력
                    if len(items) > 0:
                        print("\n🔹 첫 번째 품목의 키 구조:")
                        first_item = items[0]
                        for key in first_item.keys():
                            value = first_item.get(key, "")
                            print(f"   - {key}: {value}")
                        
                        # 품목명별 개수 집계
                        print("\n🔹 품목별 데이터 개수:")
                        item_counts = {}
                        for item in items:
                            item_name = item.get("item_name", "알 수 없음")
                            item_counts[item_name] = item_counts.get(item_name, 0) + 1
                        
                        for item_name, count in sorted(item_counts.items()):
                            print(f"   - {item_name}: {count}개")
        else:
            print(f"\n⚠️  data가 예상치 못한 타입입니다: {type(data)}")


# -----------------------------------------------
# 🔹 RAW 데이터를 DataFrame으로 변환
# -----------------------------------------------
def raw_to_dataframe(raw_data):
    """RAW 데이터를 Pandas DataFrame으로 변환"""
    if not raw_data or "data" not in raw_data:
        return None
    
    data = raw_data["data"]
    
    # data가 list인 경우 처리
    if isinstance(data, list):
        if len(data) > 0:
            data = data[0]  # 첫 번째 요소를 사용
        else:
            print("❌ data가 빈 리스트입니다.")
            return None
    
    # dict 타입 확인
    if not isinstance(data, dict):
        print(f"❌ 예상치 못한 데이터 형식: {type(data)}")
        return None
    
    # error_code 확인
    if data.get("error_code") != "000":
        print(f"❌ API 에러: {data.get('error_code')}")
        return None
    
    # item 추출
    items = data.get("item", [])
    if not items:
        print("❌ item 데이터가 없습니다.")
        return None
    
    # DataFrame 생성
    df = pd.DataFrame(items)
    
    return df


# -----------------------------------------------
# 🔹 여러 날짜의 데이터 수집 (시계열 데이터)
# -----------------------------------------------
def collect_multiple_days(days=7, category_code="200"):
    """
    여러 날짜의 데이터를 수집하여 하나의 DataFrame으로 통합
    
    Parameters:
    - days: 수집할 일수 (기본값: 7일)
    - category_code: 부류 코드
    """
    all_data = []
    
    print("\n" + "=" * 80)
    print(f"📅 최근 {days}일간의 데이터 수집 시작")
    print("=" * 80)
    
    # 오늘부터 과거로 거슬러 올라가며 데이터 수집
    for i in range(days):
        target_date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        
        print(f"\n[{i+1}/{days}] {target_date} 데이터 수집 중...")
        
        raw_data, params = get_daily_category_data(
            regday=target_date,
            category_code=category_code
        )
        
        if raw_data and "data" in raw_data:
            data = raw_data["data"]
            
            # data가 list인 경우 처리 (API 응답 구조에 따라)
            if isinstance(data, list):
                if len(data) > 0:
                    data = data[0]  # 첫 번째 요소를 사용
                else:
                    print(f"   ❌ data가 빈 리스트입니다.")
                    continue
            
            # dict 타입 확인 후 처리
            if isinstance(data, dict):
                if data.get("error_code") == "000":
                    items = data.get("item", [])
                    if items:
                        print(f"   ✅ {len(items)}개 품목 수집 성공")
                        
                        # 날짜 정보 추가
                        for item in items:
                            item["조회날짜"] = target_date
                        
                        all_data.extend(items)
                    else:
                        print(f"   ⚠️  품목 데이터가 없습니다.")
                else:
                    print(f"   ⚠️  에러 코드: {data.get('error_code')}")
            else:
                print(f"   ❌ 예상치 못한 데이터 형식: {type(data)}")
        else:
            print(f"   ❌ 데이터 수집 실패")
    
    if all_data:
        df = pd.DataFrame(all_data)
        print(f"\n✅ 총 {len(df)}개 레코드 수집 완료")
        return df
    else:
        return None


# -----------------------------------------------
# 🔹 실행 및 엑셀 저장
# -----------------------------------------------
def main():
    print("=" * 80)
    print("🧪 KAMIS 일별 부류별 도소매가격정보 API 테스트")
    print("=" * 80)
    
    # 1. 단일 날짜 테스트
    print("\n" + "=" * 80)
    print("📌 테스트 1: 단일 날짜 데이터 조회")
    print("=" * 80)
    
    raw_data, params = get_daily_category_data(
        regday=datetime.now().strftime("%Y-%m-%d"),  # 오늘 날짜
        category_code="200",  # 채소류
        country_code="1101",  # 서울
        product_cls_code="02"  # 도매
    )
    
    if raw_data:
        # 데이터 구조 분석
        analyze_raw_data(raw_data)
        
        # DataFrame 변환
        df_single = raw_to_dataframe(raw_data)
        
        if df_single is not None and not df_single.empty:
            # 엑셀 저장 (단일 날짜)
            os.makedirs("data", exist_ok=True)
            output_file_single = "data/kamis_daily_category_single.xlsx"
            
            try:
                df_single.to_excel(output_file_single, index=False)
                print("\n" + "=" * 80)
                print("✅ 단일 날짜 데이터 저장 완료!")
                print(f"📁 파일: {output_file_single}")
                print(f"📊 레코드 수: {len(df_single)}개")
                print(f"📋 컬럼 수: {len(df_single.columns)}개")
                print("=" * 80)
            except PermissionError:
                print("\n⚠️  엑셀 파일이 열려있어 저장할 수 없습니다.")
                print(f"📁 파일을 닫고 다시 실행해주세요: {output_file_single}")
    
    # 2. 여러 날짜 테스트 (시계열)
    print("\n" + "=" * 80)
    print("📌 테스트 2: 최근 7일 데이터 수집")
    print("=" * 80)
    
    df_multi = collect_multiple_days(days=7, category_code="200")
    
    if df_multi is not None and not df_multi.empty:
        # 엑셀 저장 (여러 날짜)
        output_file_multi = "data/kamis_daily_category_7days.xlsx"
        
        try:
            df_multi.to_excel(output_file_multi, index=False)
            print("\n" + "=" * 80)
            print("✅ 7일간 데이터 저장 완료!")
            print(f"📁 파일: {output_file_multi}")
            print(f"📊 총 레코드 수: {len(df_multi)}개")
            print(f"📋 컬럼 수: {len(df_multi.columns)}개")
            print("=" * 80)
            
            # 날짜별 통계
            print("\n📊 날짜별 레코드 수:")
            date_counts = df_multi["조회날짜"].value_counts().sort_index()
            for date, count in date_counts.items():
                print(f"   - {date}: {count}개")
                
        except PermissionError:
            print("\n⚠️  엑셀 파일이 열려있어 저장할 수 없습니다.")
            print(f"📁 파일을 닫고 다시 실행해주세요: {output_file_multi}")
    
    # 3. 다양한 부류 코드 테스트
    print("\n" + "=" * 80)
    print("📌 테스트 3: 다양한 부류 코드 데이터 수집")
    print("=" * 80)
    
    # ✅ 공식 부류 코드 사용
    category_names = {
        "100": "식량작물",
        "200": "채소류",
        "300": "특용작물",
        "400": "과일류",
        "500": "축산물",
        "600": "수산물"
    }
    
    all_categories_data = []
    today = datetime.now().strftime("%Y-%m-%d")
    
    for code, name in category_names.items():
        print(f"\n[{name}] 데이터 수집 중...")
        raw_data, params = get_daily_category_data(
            regday=today,
            category_code=code
        )
        
        if raw_data and "data" in raw_data:
            data = raw_data["data"]
            
            # data가 list인 경우 처리
            if isinstance(data, list):
                if len(data) > 0:
                    data = data[0]
                else:
                    print(f"   ❌ data가 빈 리스트입니다.")
                    continue
            
            # dict 타입 확인 후 처리
            if isinstance(data, dict):
                if data.get("error_code") == "000":
                    items = data.get("item", [])
                    if items:
                        print(f"   ✅ {len(items)}개 품목 수집 성공")
                        
                        # 부류명 추가
                        for item in items:
                            item["부류명"] = name
                            item["부류코드"] = code
                            item["조회날짜"] = today
                        
                        all_categories_data.extend(items)
                    else:
                        print(f"   ⚠️  품목 데이터가 없습니다.")
                else:
                    print(f"   ⚠️  에러 코드: {data.get('error_code')}")
            else:
                print(f"   ❌ 예상치 못한 데이터 형식: {type(data)}")
    
    if all_categories_data:
        df_all_categories = pd.DataFrame(all_categories_data)
        output_file_all = "data/kamis_daily_category_all.xlsx"
        
        try:
            df_all_categories.to_excel(output_file_all, index=False)
            print("\n" + "=" * 80)
            print("✅ 전체 부류 데이터 저장 완료!")
            print(f"📁 파일: {output_file_all}")
            print(f"📊 총 레코드 수: {len(df_all_categories)}개")
            print("=" * 80)
            
            # 부류별 통계
            print("\n📊 부류별 품목 수:")
            category_counts = df_all_categories["부류명"].value_counts()
            for category, count in category_counts.items():
                print(f"   - {category}: {count}개")
                
        except PermissionError:
            print("\n⚠️  엑셀 파일이 열려있어 저장할 수 없습니다.")
            print(f"📁 파일을 닫고 다시 실행해주세요: {output_file_all}")


# -----------------------------------------------
# ✅ 실행
# -----------------------------------------------
if __name__ == "__main__":
    main()

