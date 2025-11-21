"""
메인 실행 스크립트 V2
KAMIS 일별 부류별 가격 데이터 수집 → 가격 하락 상위 품목 추출 → 레시피 매칭 → 엑셀 저장
"""
import requests
import pandas as pd
import os
import re
from datetime import datetime
from price_score_utils_v2 import parse_kamis_data_v2
from recipe_api import RecipeAPI


# -----------------------------------------------
# 🔹 KAMIS 일별 부류별 가격 API 호출
# -----------------------------------------------
def get_kamis_category_data(regday=None, category_codes=None):
    """
    KAMIS 일별 부류별 도소매가격정보 가져오기
    
    Parameters:
    - regday: 조회 날짜 (YYYY-MM-DD 형식, 기본값: 오늘)
    - category_codes: 부류 코드 리스트 (기본값: 채소류, 과일류만)
    
    Returns:
    - 전체 데이터가 통합된 dict
    """
    # 기본 날짜: 오늘
    if regday is None:
        regday = datetime.now().strftime("%Y-%m-%d")
    
    # 기본 부류 코드: 채소류(200) + 과일류(400)
    if category_codes is None:
        category_codes = ["200", "400"]
    
    url = "http://www.kamis.or.kr/service/price/xml.do"
    
    all_items = []
    
    for category_code in category_codes:
        params = {
            "action": "dailyPriceByCategoryList",
            "p_cert_key": "test",
            "p_cert_id": "test",
            "p_returntype": "json",
            "p_product_cls_code": "02",  # 도매
            "p_country_code": "1101",     # 서울
            "p_regday": regday,
            "p_convert_kg_yn": "N",
            "p_item_category_code": category_code
        }
        
        try:
            r = requests.get(url, params=params, timeout=10)
            r.raise_for_status()
            
            data = r.json()
            
            if data and "data" in data:
                data_content = data["data"]
                
                # data가 list인 경우 처리
                if isinstance(data_content, list):
                    if len(data_content) > 0:
                        data_content = data_content[0]
                    else:
                        continue
                
                # dict 타입 확인
                if isinstance(data_content, dict):
                    error_code = data_content.get("error_code", "")
                    # error_code가 "000"이면 성공
                    if error_code == "000":
                        items = data_content.get("item", [])
                        if items:
                            # 부류 정보 추가
                            category_names = {
                                "100": "식량작물",
                                "200": "채소류",
                                "300": "특용작물",
                                "400": "과일류",
                                "500": "축산물",
                                "600": "수산물"
                            }
                            for item in items:
                                # 필드명 매핑 (API 문서: itemcode, kindcode)
                                if "itemcode" in item and "item_code" not in item:
                                    item["item_code"] = item.get("itemcode", "")
                                if "kindcode" in item and "kind_code" not in item:
                                    item["kind_code"] = item.get("kindcode", "")
                                
                                item["category_code"] = category_code
                                item["category_name"] = category_names.get(category_code, "기타")
                            all_items.extend(items)
                            print(f"   ✓ 부류 {category_code}: {len(items)}개 품목")
                        else:
                            print(f"   ⚠ 부류 {category_code}: 데이터는 있지만 item이 비어있습니다.")
                    else:
                        error_msg = data_content.get("error_msg", "알 수 없는 오류")
                        print(f"   ✗ 부류 {category_code} API 에러 (코드: {error_code}): {error_msg}")
        except Exception as e:
            print(f"   ✗ 부류 {category_code} 수집 실패: {e}")
    
    # 통합된 데이터 구조로 반환
    result = {
        "data": {
            "error_code": "000",
            "item": all_items
        }
    }
    
    return result


# -----------------------------------------------
# 🔹 메인 실행 함수
# -----------------------------------------------
def main():
    print("\n" + "=" * 80)
    print("KAMIS 가격 하락 품목 추천 + 레시피 매칭 시스템 (V2)")
    print("=" * 80)

    try:
        # 1. KAMIS API 데이터 수집
        print("\n[1단계] KAMIS 가격 데이터 수집")
        print("-" * 80)
        
        today = datetime.now().strftime("%Y-%m-%d")
        print(f"조회 날짜: {today}")
        print(f"조회 부류: 전체 (식량작물, 채소류, 특용작물, 과일류, 축산물, 수산물)")
        print()
        
        # 전체 부류 데이터 수집 (메인 기능)
        raw_data = get_kamis_category_data(
            regday=today,
            category_codes=["100", "200", "300", "400", "500", "600"]  # 전체 부류
        )
        
        if not raw_data or not raw_data.get("data", {}).get("item"):
            print("❌ API에서 데이터를 가져오지 못했습니다.")
            return
        
        total_items = len(raw_data["data"]["item"])
        print(f"\n✓ 총 {total_items}개 품목 수집 완료")

        # 2. 데이터 파싱 및 점수화
        print("\n[2단계] 데이터 파싱 및 점수화")
        print("-" * 80)
        
        df_parsed = parse_kamis_data_v2(raw_data, normalize_by_unit=True)
        
        if df_parsed.empty:
            print("❌ 파싱된 데이터가 없습니다.")
            return
        
        print(f"✓ 파싱 완료: {len(df_parsed)}개 품목")
        print(f"✓ 제거된 품목: {total_items - len(df_parsed)}개 (결측치 또는 중복)")

        # 3. 가격 하락 상위 10개 추출
        print("\n[3단계] 가격 하락 상위 10개 품목")
        print("-" * 80)
        
        top_10 = df_parsed.head(10)
        
        print(f"\n{'순위':^4} {'품목명':^12} {'등급':^6} {'종합하락률':^10} {'추천점수':^10}")
        print("-" * 60)
        for idx, row in top_10.iterrows():
            print(f"{idx+1:2d}위  {row['품목명(정제)']:10s} {row['등급']:6s} "
                  f"{row['종합하락률(%)']:8.2f}%  {row['추천점수(0-100)']:8.1f}점")

        # 4. 레시피 매칭
        print("\n[4단계] 레시피 매칭")
        print("-" * 80)
        
        recipe_api = RecipeAPI()
        result_data = []

        for idx, row in top_10.iterrows():
            rank = idx + 1
            item_name = row["품목명(정제)"]
            
            print(f"\n[{rank}/10] {item_name} 레시피 검색 중...")
            
            # 축산물 품목 리스트
            MEAT_ITEMS = ["소", "돼지", "닭", "오리", "양", "염소", "칠면조"]
            
            # 수산물 품목 리스트 (부류코드 600번대)
            SEAFOOD_ITEMS = [
                "고등어", "갈치", "명태", "삼치", "물오징어", "오징어", 
                "마른멸치", "멸치", "북어", "마른오징어", "김", "마른김",
                "마른미역", "미역", "굴", "전복", "새우", "홍합", "가리비", 
                "건다시마", "다시마", "쭈꾸미", "낙지", "문어", "조기", "광어",
                "우럭", "연어", "참치", "방어", "꽁치", "아귀", "가오리"
            ]
            
            # 채소류 세분화
            LEAFY_VEGETABLES = ["상추", "배추", "양배추", "시금치", "깻잎", "청경채", "케일", "치커리", "적상추", "청상추"]
            ROOT_VEGETABLES = ["무", "당근", "감자", "고구마", "우엉", "연근", "토란", "비트"]
            FRUIT_VEGETABLES = ["오이", "호박", "애호박", "토마토", "가지", "파프리카", "피망", "고추", "청양고추", "꽈리고추"]
            SEASONING_VEGETABLES = ["대파", "쪽파", "양파", "마늘", "생강", "풋고추"]
            
            # 과일류 (괄호 안 품종 무시하고 기본 과일명으로만 검색)
            FRUITS = [
                "사과", "배", "딸기", "포도", "수박", "참외", "바나나", "귤", "감귤", "감", "단감", 
                "복숭아", "자두", "키위", "망고", "파인애플", "메론", "체리", "블루베리", 
                "레몬", "오렌지", "참다래", "토마토", "방울토마토"
            ]
            
            # 곡물/특용작물
            GRAINS = ["쌀", "찹쌀", "현미", "보리", "밀", "콩", "팥", "녹두", "옥수수"]
            SPECIAL_CROPS = ["고구마순", "땅콩", "참깨", "들깨", "건고추", "마른고추"]
            
            # 일반적으로 많이 쓰이는 부위
            COMMON_PARTS = ["삼겹살", "목심", "가슴살", "안심", "등심"]
            
            # 레시피 검색
            search_keywords = []
            if '(' in item_name and ')' in item_name:
                main_item = item_name.split('(')[0].strip()
                part = item_name.split('(')[1].split(')')[0].strip()
                
                # 축산물인지 확인
                if main_item in MEAT_ITEMS:
                    # 일반적인 부위인 경우 부위명도 포함
                    if part in COMMON_PARTS:
                        search_keywords = [
                            part.lower(),                       # "삼겹살"
                            f"{main_item} {part}".lower(),      # "돼지 삼겹살"
                            f"{main_item}고기 {part}".lower(),  # "돼지고기 삼겹살"
                        ]
                    elif part == "갈비":
                        # 갈비는 특별 처리
                        search_keywords = [
                            part.lower(),                       # "갈비"
                            f"{main_item} {part}".lower(),      # "돼지 갈비"
                            f"{main_item}고기 {part}".lower(),  # "돼지고기 갈비"
                        ]
                    else:
                        # 특수 부위는 품목+부위로만
                        search_keywords = [
                            f"{main_item} {part}".lower(),      # "돼지 목심"
                            f"{main_item}고기 {part}".lower(),  # "돼지고기 목심"
                        ]
                # 수산물인지 확인
                elif main_item in SEAFOOD_ITEMS:
                    # 수산물: 품목명 + 대표 요리법 키워드
                    search_keywords = [main_item.lower()]
                    
                    # 생선류: 조림/구이 추가
                    if main_item in ["고등어", "갈치", "삼치", "조기", "꽁치", "방어"]:
                        search_keywords.extend([f"{main_item}조림", f"{main_item}구이"])
                    # 오징어류 (물오징어, 마른오징어 → 오징어로 통합)
                    elif main_item in ["오징어", "물오징어", "마른오징어"]:
                        search_keywords = ["오징어", "오징어볶음", "오징어무침"]
                    # 명태/북어
                    elif main_item in ["명태", "북어"]:
                        search_keywords.extend(["북어국", "명태조림", "황태"])
                    # 조개/해산물
                    elif main_item in ["굴", "전복", "새우", "홍합", "가리비"]:
                        search_keywords.append(f"{main_item}요리")
                    # 마른 것 → 원래 이름도 검색
                    elif main_item.startswith("마른"):
                        base_name = main_item.replace("마른", "")
                        if base_name:
                            search_keywords.append(base_name.lower())
                
                # 채소류 세분화 검색
                elif main_item in LEAFY_VEGETABLES:
                    if main_item in ["상추", "적상추", "청상추"]:
                        search_keywords = ["상추", "상추무침", "상추겉절이", "쌈", "쌈장", "샐러드"]
                    elif main_item == "깻잎":
                        search_keywords = ["깻잎", "깻잎나물", "깻잎장아찌", "쌈"]
                    elif main_item == "배추":
                        search_keywords = ["배추", "김치", "배추김치", "배추전"]
                    elif main_item == "시금치":
                        search_keywords = ["시금치", "시금치나물", "시금치된장국"]
                    elif main_item == "양배추":
                        search_keywords = ["양배추", "양배추볶음", "양배추샐러드", "코울슬로"]
                    else:
                        search_keywords = [main_item.lower()]
                
                elif main_item in ROOT_VEGETABLES:
                    search_keywords = [main_item.lower()]
                    if main_item in ["무", "당근"]:
                        search_keywords.append(f"{main_item}조림")
                
                elif main_item in FRUIT_VEGETABLES:
                    search_keywords = [main_item.lower()]
                    if main_item == "호박" or main_item == "애호박":
                        search_keywords.append("호박")
                
                elif main_item in SEASONING_VEGETABLES:
                    if main_item == "대파":
                        search_keywords = ["대파", "파"]
                    elif main_item == "쪽파":
                        search_keywords = ["쪽파", "파"]
                    else:
                        search_keywords = [main_item.lower()]
                
                elif main_item in FRUITS:
                    # 과일: 괄호 안 품종 무시, 기본 과일명으로만 검색
                    if main_item in ["감귤", "귤"]:
                        search_keywords = ["귤", "감귤"]
                    elif main_item == "단감":
                        search_keywords = ["감", "단감"]
                    else:
                        search_keywords = [main_item.lower()]
                
                else:
                    # 기타: 품목명만 검색
                    search_keywords = [main_item.lower()]
            else:
                # 괄호 없는 일반 품목
                # 수산물 확인
                if item_name in SEAFOOD_ITEMS:
                    search_keywords = [item_name.lower()]
                    
                    # 생선류: 조림/구이 추가
                    if item_name in ["고등어", "갈치", "삼치", "조기", "꽁치", "방어"]:
                        search_keywords.extend([f"{item_name}조림", f"{item_name}구이"])
                    # 오징어류 (물오징어, 마른오징어 → 오징어로 통합)
                    elif item_name in ["오징어", "물오징어", "마른오징어"]:
                        search_keywords = ["오징어", "오징어볶음", "오징어무침"]
                    # 명태/북어
                    elif item_name in ["명태", "북어"]:
                        search_keywords.extend(["북어국", "명태조림", "황태"])
                    # 조개/해산물
                    elif item_name in ["굴", "전복", "새우", "홍합", "가리비"]:
                        search_keywords.append(f"{item_name}요리")
                    # 마른 것 → 원래 이름도 검색
                    elif item_name.startswith("마른"):
                        base_name = item_name.replace("마른", "")
                        if base_name:
                            search_keywords.append(base_name.lower())
                
                # 채소류 확인
                elif item_name in LEAFY_VEGETABLES:
                    if item_name in ["상추", "적상추", "청상추"]:
                        search_keywords = ["상추", "상추무침", "상추겉절이", "쌈", "쌈장", "샐러드"]
                    elif item_name == "깻잎":
                        search_keywords = ["깻잎", "깻잎나물", "깻잎장아찌", "쌈"]
                    elif item_name == "배추":
                        search_keywords = ["배추", "김치", "배추김치", "배추전"]
                    elif item_name == "시금치":
                        search_keywords = ["시금치", "시금치나물", "시금치된장국"]
                    elif item_name == "양배추":
                        search_keywords = ["양배추", "양배추볶음", "양배추샐러드", "코울슬로"]
                    else:
                        search_keywords = [item_name.lower()]
                
                elif item_name in ROOT_VEGETABLES:
                    search_keywords = [item_name.lower()]
                    if item_name in ["무", "당근"]:
                        search_keywords.append(f"{item_name}조림")
                
                elif item_name in FRUIT_VEGETABLES:
                    search_keywords = [item_name.lower()]
                    if item_name == "호박" or item_name == "애호박":
                        search_keywords.append("호박")
                
                elif item_name in SEASONING_VEGETABLES:
                    if item_name == "대파":
                        search_keywords = ["대파", "파"]
                    elif item_name == "쪽파":
                        search_keywords = ["쪽파", "파"]
                    else:
                        search_keywords = [item_name.lower()]
                
                elif item_name in FRUITS:
                    # 과일: 괄호 안 품종 무시, 기본 과일명으로만 검색
                    if item_name in ["감귤", "귤"]:
                        search_keywords = ["귤", "감귤"]
                    elif item_name == "단감":
                        search_keywords = ["감", "단감"]
                    else:
                        search_keywords = [item_name.lower()]
                
                else:
                    search_keywords = [item_name.lower()]
            
            # 네거티브 필터 (갈비의 경우 다른 품목 제외)
            exclude_keywords = []
            if '(' in item_name and ')' in item_name:
                main_check = item_name.split('(')[0].strip()
                part_check = item_name.split('(')[1].split(')')[0].strip()
                
                if part_check == "갈비" and main_check in MEAT_ITEMS:
                    other_meats = [m for m in ["소", "돼지", "닭", "오리", "양"] if m != main_check]
                    exclude_keywords = other_meats
            
            recipes_found = []
            seen_codes = set()

            for start in range(1, 301, 100):
                response = recipe_api.get_recipe_list(start, start + 99)
                recipes = recipe_api.parse_recipe_data(response)

                if not recipes:
                    break

                for r in recipes:
                    code = r.get("recipe_code", "")
                    if code in seen_codes:
                        continue

                    r_name = str(r.get("recipe_name", "")).lower()
                    r_ing = str(r.get("ingredients_raw", "")).lower()

                    # 네거티브 필터 체크
                    if exclude_keywords:
                        skip = False
                        for exclude in exclude_keywords:
                            # 단어 경계를 고려한 매칭
                            exclude_pattern = r'(?:^|[\s,\(\)\[\]·])' + re.escape(exclude) + r'(?:[\s,\(\)\[\]·갈비고기])'
                            if re.search(exclude_pattern, r_name) or re.search(exclude_pattern, r_ing):
                                skip = True
                                break
                        if skip:
                            continue
                    
                    # 여러 키워드 중 하나라도 매치되면 추가
                    for keyword in search_keywords:
                        if keyword in r_name or keyword in r_ing:
                            recipes_found.append(r)
                            seen_codes.add(code)
                            break

                    if len(recipes_found) >= 3:
                        break

                if len(recipes_found) >= 3:
                    break
            
            print(f"   → {len(recipes_found)}개 레시피 발견")

            # 레시피 정보 정리
            recipe_names = []
            recipe_types = []
            recipe_ingredients = []

            for r in recipes_found[:3]:
                recipe_names.append(r.get("recipe_name", ""))
                recipe_types.append(r.get("recipe_type", ""))
                ing = r.get("ingredients", [])
                recipe_ingredients.append(", ".join(ing) if isinstance(ing, list) else str(ing))

            while len(recipe_names) < 3:
                recipe_names.append("")
                recipe_types.append("")
                recipe_ingredients.append("")

            # 행 데이터 저장
            result_row = {
                "순위": rank,
                "품목명": item_name,
                "품종명": row.get("품종명", ""),
                "등급": row.get("등급", ""),
                "단위": row.get("단위", ""),
                "당일가격": row.get("당일가격", 0),
                "1일전가격": row.get("1일전가격", 0),
                "1주일전가격": row.get("1주일전가격", 0),
                "2주일전가격": row.get("2주일전가격", 0),
                "1개월전가격": row.get("1개월전가격", 0),
                "1년전가격": row.get("1년전가격", 0),
                "일평년가격": row.get("일평년가격", 0),
                "1일전대비하락률(%)": row.get("1일전대비하락률(%)", 0),
                "1주일전대비하락률(%)": row.get("1주일전대비하락률(%)", 0),
                "2주일전대비하락률(%)": row.get("2주일전대비하락률(%)", 0),
                "1개월전대비하락률(%)": row.get("1개월전대비하락률(%)", 0),
                "1년전대비하락률(%)": row.get("1년전대비하락률(%)", 0),
                "일평년대비하락률(%)": row.get("일평년대비하락률(%)", 0),
                "종합하락률(%)": row.get("종합하락률(%)", 0),
                "추천점수": row.get("추천점수(0-100)", 0),
                "레시피1": recipe_names[0],
                "레시피2": recipe_names[1],
                "레시피3": recipe_names[2],
                "레시피1유형": recipe_types[0],
                "레시피2유형": recipe_types[1],
                "레시피3유형": recipe_types[2],
                "레시피1재료": recipe_ingredients[0],
                "레시피2재료": recipe_ingredients[1],
                "레시피3재료": recipe_ingredients[2],
            }

            result_data.append(result_row)

        # 5. 엑셀 저장
        print("\n[5단계] 엑셀 저장")
        print("-" * 80)

        df_result = pd.DataFrame(result_data)
        
        # output 폴더 생성
        os.makedirs("output", exist_ok=True)
        output_file = "output/가격하락_품목_레시피_추천_v2.xlsx"

        # 기존 파일 삭제
        if os.path.exists(output_file):
            try:
                os.remove(output_file)
            except:
                pass

        # 엑셀 저장
        try:
            with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
                df_result.to_excel(writer, sheet_name="가격하락상위10개", index=False)
                df_parsed.to_excel(writer, sheet_name="전체데이터", index=False)
            
            print(f"✓ 저장 완료: {output_file}")
            print(f"  - 시트1: 가격하락상위10개 (레시피 포함)")
            print(f"  - 시트2: 전체데이터 ({len(df_parsed)}개 품목)")
        except PermissionError:
            print(f"⚠️  파일이 열려있어 저장할 수 없습니다: {output_file}")
            print("   파일을 닫고 다시 실행해주세요.")
        except Exception as e:
            print(f"❌ 저장 실패: {e}")

        print("\n" + "=" * 80)
        print("✅ 작업 완료! 🎉")
        print("=" * 80)

    except Exception as e:
        print("\n❌ 오류 발생:", e)
        import traceback
        traceback.print_exc()


# -----------------------------------------------
# ✅ 실행
# -----------------------------------------------
if __name__ == "__main__":
    main()

