"""
Streamlit 웹 앱 V2 - 가격 하락 품목 레시피 추천 시스템
- 새 API 사용: dailyPriceByCategoryList
- 6개 과거 시점 데이터 활용
- 부류별 필터링 가능
"""
import streamlit as st
import pandas as pd
import requests
import re
import io
from datetime import datetime
from price_score_utils_v2 import parse_kamis_data_v2
from recipe_api import RecipeAPI


# -----------------------------------------------
# 🔹 페이지 설정
# -----------------------------------------------
st.set_page_config(
    page_title="가격 하락 품목 레시피 추천 V2",
    page_icon="🥗",
    layout="wide"
)


# -----------------------------------------------
# 🔹 KAMIS API 호출 함수 (캐싱)
# -----------------------------------------------
@st.cache_data(ttl=3600)  # 1시간 캐싱
def get_kamis_category_data(regday, category_codes_tuple):
    """
    KAMIS 일별 부류별 가격 데이터 가져오기
    
    Parameters:
    - regday: 조회 날짜
    - category_codes_tuple: 부류 코드 튜플 (캐시 키로 사용하기 위해 tuple)
    """
    # tuple을 list로 변환
    category_codes = list(category_codes_tuple)
    url = "http://www.kamis.or.kr/service/price/xml.do"
    
    all_items = []
    
    # 병렬 처리로 속도 개선
    from concurrent.futures import ThreadPoolExecutor, as_completed
    
    def fetch_category(category_code):
        """단일 카테고리 데이터 가져오기 (반환값: (items, error_message))"""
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
                        return [], None
                
                # dict 타입 확인
                if isinstance(data_content, dict):
                    error_code = data_content.get("error_code", "")
                    # error_code가 "000"이면 성공, 다른 값이면 에러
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
                                # JSON 응답에서는 item_code, kind_code 또는 itemcode, kindcode일 수 있음
                                if "itemcode" in item and "item_code" not in item:
                                    item["item_code"] = item.get("itemcode", "")
                                if "kindcode" in item and "kind_code" not in item:
                                    item["kind_code"] = item.get("kindcode", "")
                                
                                item["category_code"] = category_code
                                item["category_name"] = category_names.get(category_code, "기타")
                            return items, None
                        else:
                            return [], f"부류 {category_code}: 데이터는 있지만 item이 비어있습니다."
                    else:
                        error_msg = data_content.get("error_msg", "알 수 없는 오류")
                        return [], f"부류 {category_code} API 에러 (코드: {error_code}): {error_msg}"
        except Exception as e:
            return [], f"부류 {category_code} 수집 실패: {e}"
        
        return [], None
    
    # 병렬 처리로 모든 카테고리 동시에 가져오기
    with ThreadPoolExecutor(max_workers=6) as executor:
        future_to_category = {executor.submit(fetch_category, code): code for code in category_codes}
        
        for future in as_completed(future_to_category):
            category_code = future_to_category[future]
            try:
                items, error_msg = future.result()
                if error_msg:
                    st.warning(error_msg)  # 메인 스레드에서 경고 표시
                if items:
                    all_items.extend(items)
            except Exception as e:
                st.warning(f"부류 {category_code} 처리 중 오류: {e}")
    
    
    # 통합된 데이터 구조로 반환
    result = {
        "data": {
            "error_code": "000",
            "item": all_items
        }
    }
    
    return result


# -----------------------------------------------
# 🔹 점수 색상/상태 함수
# -----------------------------------------------
def get_score_badge(score):
    """점수에 따라 색상 뱃지 반환 (0 ~ 100)"""
    if score >= 70:
        return "🟢", "강력 추천", "success"
    elif score >= 50:
        return "🟡", "추천", "normal"
    elif score >= 30:
        return "⚪", "보통", "off"
    else:
        return "🔴", "주의", "inverse"


# -----------------------------------------------
# 🔹 레시피 상세 정보 표시 함수
# -----------------------------------------------
def show_recipe_detail(recipe):
    """레시피 상세 정보 표시 (이미지, 재료, 조리 순서)"""
    # 대표 이미지
    img_url = recipe.get('img_url', '')
    if img_url and img_url.strip() and img_url != '-':
        st.image(img_url)
    
    # 기본 정보
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**유형:** {recipe.get('recipe_type', '-')}")
    with col2:
        calories = recipe.get('calories', '-')
        if calories and str(calories).strip() and str(calories) != '-':
            st.markdown(f"**열량:** {calories} kcal")
    
    # 재료
    st.markdown("#### 🥘 재료")
    ingredients_raw = recipe.get('ingredients_raw', '')
    if ingredients_raw:
        st.info(ingredients_raw)
    else:
        ingredients = recipe.get('ingredients', [])
        if ingredients:
            st.info(", ".join(ingredients))
        else:
            st.info("재료 정보가 없습니다.")
    
    # 조리 순서
    st.markdown("#### 👨‍🍳 조리 순서")
    instruction_steps = recipe.get('instruction_steps', [])
    
    if instruction_steps:
        for step_info in instruction_steps:
            step_num = step_info.get('step', 0)
            step_text = step_info.get('text', '')
            step_img = step_info.get('img_url', '')
            
            # 단계 번호와 설명
            st.markdown(f"**{step_num}단계**")
            st.write(step_text)
            
            # 단계 이미지 (있으면)
            if step_img and step_img.strip() and step_img != '-':
                st.image(step_img)
            
            st.markdown("---")
    else:
        # instruction_steps가 없으면 instructions 사용
        instructions = recipe.get('instructions', '')
        if instructions:
            st.write(instructions)
        else:
            st.info("조리 순서 정보가 없습니다.")


# -----------------------------------------------
# 🔹 레시피 검색 함수 (캐싱)
# -----------------------------------------------
@st.cache_data(ttl=3600)  # 1시간 캐싱 (테스트용 짧게 조정)
def search_recipes(_recipe_api, item_name, max_results=3, max_search=600):
    """품목명으로 레시피 검색 (개선된 로직)"""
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
    
    # 계란/달걀 (축산물이지만 레시피 검색에 자주 사용)
    EGG_ITEMS = ["계란", "달걀", "계란류"]
    
    # 일반적으로 많이 쓰이는 부위 (부위명만으로도 검색 가능)
    COMMON_PARTS = [
        "삼겹살", "목심", "가슴살", "안심", "등심", 
        "설도", "양지", "앞다리", "뒷다리", "갈비살"
    ]
    # 갈비는 여러 품목에 공통으로 있어서 필터링 필요
    
    # 소고기 특화 부위
    BEEF_PARTS = ["안심", "등심", "설도", "양지", "갈비", "갈비살", "차돌박이", "우둔", "홍두깨"]
    # 돼지고기 특화 부위
    PORK_PARTS = ["삼겹살", "목심", "앞다리", "뒷다리", "갈비", "갈비살", "항정살", "돼지갈비"]
    # 닭고기 특화 부위
    CHICKEN_PARTS = ["다리", "날개", "가슴살", "닭다리", "닭날개", "닭가슴"]
    
    # 검색 키워드 생성
    search_keywords = []
    
    if '(' in item_name and ')' in item_name:
        main_item = item_name.split('(')[0].strip()
        part = item_name.split('(')[1].split(')')[0].strip()
        
        # 축산물인지 확인
        if main_item in MEAT_ITEMS:
            # 소고기 특화 부위 처리
            if main_item == "소" and part in BEEF_PARTS:
                if part in ["안심", "등심", "설도", "양지"]:
                    # 고급 부위는 부위명만으로도 검색
                    search_keywords = [
                        part,                       # "안심"
                        f"{main_item} {part}",      # "소 안심"
                        f"{main_item}고기 {part}",  # "소고기 안심"
                        f"{part}구이",              # "안심구이"
                        f"{part}스테이크",          # "안심스테이크"
                    ]
                elif part in ["갈비", "갈비살"]:
                    # 갈비는 특별 처리
                    search_keywords = [
                        f"{main_item} {part}",      # "소 갈비"
                        f"{main_item}고기 {part}",  # "소고기 갈비"
                        f"{main_item}갈비",         # "소갈비"
                        f"{part}구이",              # "갈비구이"
                    ]
                else:
                    search_keywords = [
                        part,                       # 부위명
                        f"{main_item} {part}",      # "소 부위"
                        f"{main_item}고기 {part}",  # "소고기 부위"
                    ]
            # 돼지고기 특화 부위 처리
            elif main_item == "돼지" and part in PORK_PARTS:
                if part in ["삼겹살", "목심"]:
                    # 인기 부위는 부위명만으로도 검색
                    search_keywords = [
                        part,                       # "삼겹살"
                        f"{main_item} {part}",      # "돼지 삼겹살"
                        f"{main_item}고기 {part}",  # "돼지고기 삼겹살"
                        f"{part}구이",              # "삼겹살구이"
                        f"{part}볶음",              # "삼겹살볶음"
                    ]
                elif part in ["갈비", "갈비살"]:
                    search_keywords = [
                        f"{main_item} {part}",      # "돼지 갈비"
                        f"{main_item}고기 {part}",  # "돼지고기 갈비"
                        f"{main_item}갈비",         # "돼지갈비"
                        f"{part}구이",              # "갈비구이"
                    ]
                else:
                    search_keywords = [
                        part,                       # 부위명
                        f"{main_item} {part}",      # "돼지 부위"
                        f"{main_item}고기 {part}",  # "돼지고기 부위"
                    ]
            # 닭고기 특화 부위 처리
            elif main_item == "닭":
                if part in ["절단육", "육계", "닭고기"]:
                    # 특수한 경우는 품목명만으로 검색
                    search_keywords = [
                        main_item,                  # "닭"
                        f"{main_item}고기",         # "닭고기"
                        f"{main_item}요리",         # "닭요리"
                        f"{main_item}볶음",         # "닭볶음"
                        f"{main_item}튀김",         # "닭튀김"
                    ]
                elif part in CHICKEN_PARTS:
                    # 닭 부위는 품목+부위로 검색
                    search_keywords = [
                        f"{main_item} {part}",      # "닭 다리"
                        f"{main_item}고기 {part}",  # "닭고기 다리"
                        part,                       # "닭다리"
                        f"{part}구이",              # "닭다리구이"
                    ]
                else:
                    # 기타 부위
                    search_keywords = [
                        main_item,                  # "닭"
                        f"{main_item}고기",         # "닭고기"
                        f"{main_item} {part}",      # "닭 부위"
                        f"{main_item}고기 {part}",  # "닭고기 부위"
                    ]
            # 일반적인 부위인 경우
            elif part in COMMON_PARTS:
                search_keywords = [
                    part,                       # "삼겹살" (부위명만)
                    f"{main_item} {part}",      # "돼지 삼겹살"
                    f"{main_item}고기 {part}",  # "돼지고기 삼겹살"
                ]
            elif part == "갈비":
                # 갈비는 특별 처리 (부위명 포함하되, 필터링 필요)
                search_keywords = [
                    f"{main_item} {part}",      # "돼지 갈비"
                    f"{main_item}고기 {part}",  # "돼지고기 갈비"
                    f"{main_item}갈비",         # "돼지갈비"
                ]
            else:
                # 특수 부위는 품목+부위로만, 하지만 품목명도 포함
                search_keywords = [
                    main_item,                  # "돼지" (품목명만)
                    f"{main_item}고기",         # "돼지고기"
                    f"{main_item} {part}",      # "돼지 목심"
                    f"{main_item}고기 {part}",  # "돼지고기 목심"
                ]
        # 수산물인지 확인
        elif main_item in SEAFOOD_ITEMS:
            # 수산물: 품목명 + 대표 요리법 키워드
            search_keywords = [main_item]
            
            # 생선류: 조림/구이 추가
            if main_item in ["고등어", "갈치", "삼치", "조기", "꽁치", "방어"]:
                search_keywords = [main_item, f"{main_item}조림", f"{main_item}구이"]
            # 오징어류 (물오징어, 마른오징어 → 오징어로 통합)
            elif main_item in ["오징어", "물오징어", "마른오징어"]:
                search_keywords = ["오징어", "오징어볶음", "오징어무침"]
            # 명태/북어
            elif main_item in ["명태", "북어"]:
                search_keywords = [main_item, "북어국", "명태조림", "황태"]
            # 조개/해산물
            elif main_item in ["굴", "전복", "새우", "홍합", "가리비"]:
                search_keywords = [main_item, f"{main_item}요리"]
            # 마른 것 → 원래 이름도 검색
            elif main_item.startswith("마른"):
                base_name = main_item.replace("마른", "")
                search_keywords = [main_item]
                if base_name:
                    search_keywords.append(base_name)
            else:
                search_keywords = [main_item]
        
        # 채소류 세분화 검색
        elif main_item in LEAFY_VEGETABLES:
            # 엽채류: 특정 요리법 키워드 추가
            if main_item in ["상추", "적상추", "청상추"]:
                # 상추 자체 키워드 우선 + 구체적인 상추 요리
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
                search_keywords = [main_item]
        
        elif main_item in ROOT_VEGETABLES:
            # 근채류: 품목명 검색
            search_keywords = [main_item]
            if main_item in ["무", "당근"]:
                search_keywords.append(f"{main_item}조림")
        
        elif main_item in FRUIT_VEGETABLES:
            # 과채류: 품목명 검색
            search_keywords = [main_item]
            if main_item == "호박" or main_item == "애호박":
                search_keywords.append("호박")  # 통합 검색
        
        elif main_item in SEASONING_VEGETABLES:
            # 양념채소: 대파는 "파"로도 검색
            if main_item == "대파":
                search_keywords = ["대파", "파"]
            elif main_item == "쪽파":
                search_keywords = ["쪽파", "파"]
            else:
                search_keywords = [main_item]
        
        elif main_item in FRUITS:
            # 과일: 괄호 안 품종 무시, 기본 과일명으로만 검색
            if main_item in ["감귤", "귤"]:
                # 감귤은 "귤"로도 많이 검색됨
                search_keywords = ["귤", "감귤"]
            elif main_item == "단감":
                # 단감은 "감"으로도 검색
                search_keywords = ["감", "단감"]
            else:
                # 대부분 과일은 기본 이름만
                search_keywords = [main_item]
        
        else:
            # 기타: 품목명만 검색 (품종 무시)
            search_keywords = [main_item]
    else:
        # 괄호 없는 일반 품목
        # 계란/달걀 확인
        if item_name in EGG_ITEMS or "계란" in item_name or "달걀" in item_name:
            search_keywords = ["계란", "달걀", "계란요리", "달걀요리", "계란볶음", "계란찜", "스크램블"]
        # 수산물 확인
        elif item_name in SEAFOOD_ITEMS:
            # 생선류: 조림/구이 추가
            if item_name in ["고등어", "갈치", "삼치", "조기", "꽁치", "방어"]:
                search_keywords = [item_name, f"{item_name}조림", f"{item_name}구이"]
            # 오징어류 (물오징어, 마른오징어 → 오징어로 통합)
            elif item_name in ["오징어", "물오징어", "마른오징어"]:
                search_keywords = ["오징어", "오징어볶음", "오징어무침"]
            # 명태/북어
            elif item_name in ["명태", "북어"]:
                search_keywords = [item_name, "북어국", "명태조림", "황태"]
            # 조개/해산물
            elif item_name in ["굴", "전복", "새우", "홍합", "가리비"]:
                search_keywords = [item_name, f"{item_name}요리"]
            # 마른 것 → 원래 이름도 검색
            elif item_name.startswith("마른"):
                base_name = item_name.replace("마른", "")
                search_keywords = [item_name]
                if base_name:
                    search_keywords.append(base_name)
            else:
                search_keywords = [item_name]
        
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
                search_keywords = [item_name]
        
        elif item_name in ROOT_VEGETABLES:
            search_keywords = [item_name]
            if item_name in ["무", "당근"]:
                search_keywords.append(f"{item_name}조림")
        
        elif item_name in FRUIT_VEGETABLES:
            search_keywords = [item_name]
            if item_name == "호박" or item_name == "애호박":
                search_keywords.append("호박")
        
        elif item_name in SEASONING_VEGETABLES:
            if item_name == "대파":
                search_keywords = ["대파", "파"]
            elif item_name == "쪽파":
                search_keywords = ["쪽파", "파"]
            else:
                search_keywords = [item_name]
        
        elif item_name in FRUITS:
            # 과일: 괄호 안 품종 무시, 기본 과일명으로만 검색
            if item_name in ["감귤", "귤"]:
                search_keywords = ["귤", "감귤"]
            elif item_name == "단감":
                search_keywords = ["감", "단감"]
            else:
                search_keywords = [item_name]
        
        else:
            search_keywords = [item_name]
    
    # 🔹 모든 검색 키워드를 소문자로 변환
    search_keywords = [kw.lower() for kw in search_keywords]
    
    found_recipes_priority = []  # 우선순위 높은 레시피 (레시피명에 포함)
    found_recipes_secondary = []  # 우선순위 낮은 레시피 (재료에만 포함)
    seen_codes = set()  # 중복 제거용
    
    # 네거티브 필터 (갈비의 경우 다른 품목 제외)
    exclude_keywords = []
    if '(' in item_name and ')' in item_name:
        main_item_check = item_name.split('(')[0].strip()
        part_check = item_name.split('(')[1].split(')')[0].strip()
        
        if part_check == "갈비" and main_item_check in MEAT_ITEMS:
            # 돼지(갈비)면 "소", "닭" 제외
            other_meats = [m for m in ["소", "돼지", "닭", "오리", "양"] if m != main_item_check]
            exclude_keywords = other_meats
    
    for start in range(1, max_search, 100):
        end = min(start + 99, max_search)
        try:
            response = _recipe_api.get_recipe_list(start, end)
            if not response:
                # API 응답이 없으면 중단
                break
            recipes = _recipe_api.parse_recipe_data(response)
            
            if not recipes:
                # 레시피가 없으면 다음 배치로
                continue
        except Exception as e:
            # API 호출 오류 발생 시 경고하고 계속 진행
            print(f"[레시피 검색] API 호출 오류 ({start}~{end}): {e}")
            continue
        
        for recipe in recipes:
            recipe_code = recipe.get('recipe_code', '')
            if recipe_code in seen_codes:
                continue
            
            recipe_name = str(recipe.get('recipe_name', '')).lower()
            ingredients_raw = str(recipe.get('ingredients_raw', '')).lower()
            
            # 네거티브 필터 체크 (다른 품목 포함된 레시피 제외)
            if exclude_keywords:
                skip = False
                for exclude in exclude_keywords:
                    # 단어 경계를 고려한 매칭 ("소"가 "소스"에 매칭되지 않도록)
                    exclude_pattern = r'(?:^|[\s,\(\)\[\]·])' + re.escape(exclude) + r'(?:[\s,\(\)\[\]·갈비고기])'
                    if re.search(exclude_pattern, recipe_name) or re.search(exclude_pattern, ingredients_raw):
                        skip = True
                        break
                if skip:
                    continue
            
            # 여러 키워드 중 하나라도 매치되면 추가
            matched = False
            for search_keyword in search_keywords:
                keyword_lower = search_keyword.lower().strip()
                
                # 단어 경계를 고려한 매칭
                pattern = r'(?:^|[\s,\(\)\[\]·])' + re.escape(keyword_lower) + r'(?:$|[\s,\(\)\[\]·])'
                
                # 1순위: 레시피명에 포함
                if re.search(pattern, recipe_name):
                    if recipe not in found_recipes_priority:
                        found_recipes_priority.append(recipe)
                        seen_codes.add(recipe_code)
                        matched = True
                        break
                # 2순위: 재료에만 포함
                elif re.search(pattern, ingredients_raw):
                    if recipe not in found_recipes_secondary:
                        found_recipes_secondary.append(recipe)
                        seen_codes.add(recipe_code)
                        matched = True
                        break
            
            if len(found_recipes_priority) >= max_results:
                break
        
        if len(found_recipes_priority) >= max_results:
            break
    
    # 우선순위 높은 레시피 먼저, 부족하면 우선순위 낮은 레시피로 채움
    result = found_recipes_priority[:max_results]
    if len(result) < max_results:
        result.extend(found_recipes_secondary[:max_results - len(result)])
    
    return result


# -----------------------------------------------
# 🔹 메인 앱
# -----------------------------------------------
def main():
    # 타이틀
    st.title("🥗 가격 하락 품목 레시피 추천 시스템 V2")
    st.markdown("---")
    
    # 사이드바 - 설정
    with st.sidebar:
        st.header("⚙️ 설정")
        
        # 날짜 선택
        target_date = st.date_input(
            "조회 날짜",
            value=datetime.now(),
            max_value=datetime.now()
        )
        target_date_str = target_date.strftime("%Y-%m-%d")
        
        # 부류 선택 (기본값: 전체 선택)
        st.subheader("데이터 수집 부류")
        
        category_options = {
            "100": "식량작물",
            "200": "채소류",
            "300": "특용작물",
            "400": "과일류",
            "500": "축산물",
            "600": "수산물"
        }
        
        # 전체 선택 옵션
        select_all = st.checkbox("🌐 전체 부류 선택", value=True, key="select_all")
        
        selected_categories = []
        if select_all:
            selected_categories = list(category_options.keys())
        else:
            st.markdown("**개별 선택:**")
            for code, name in category_options.items():
                if st.checkbox(name, value=False, key=f"cat_{code}"):
                    selected_categories.append(code)
        
        if not selected_categories:
            st.warning("⚠️ 최소 1개 부류를 선택해주세요!")
            return
        
        st.markdown("---")
        
        # 표시 개수
        top_n = st.slider("표시할 품목 수", 5, 20, 10)
        
        # 데이터 로드 버튼
        load_button = st.button("🔄 데이터 불러오기", type="primary")
        
        st.markdown("---")
        
        st.markdown("---")
        
        # 캐시 클리어 버튼
        st.subheader("🧹 캐시 관리")
        if st.button("🔄 레시피 캐시 클리어", help="레시피 검색 결과를 다시 불러옵니다"):
            st.cache_data.clear()
            st.success("✅ 캐시가 클리어되었습니다!")
            st.info("💡 레시피 검색 버튼을 다시 눌러주세요.")
    
    # 🔹 부류 선택이 변경되었는지 체크
    current_categories = tuple(sorted(selected_categories))
    previous_categories = st.session_state.get('previous_categories', None)
    
    # 부류가 변경되었으면 세션 초기화
    if previous_categories != current_categories:
        st.session_state.clear()
        st.session_state['previous_categories'] = current_categories
    
    # 메인 영역
    if load_button or 'df_parsed' not in st.session_state:
        # 데이터 로드 시작 시 플래그 초기화
        st.session_state['data_loaded'] = False
        
        with st.spinner("📡 KAMIS API에서 데이터 가져오는 중..."):
            # 캐시가 제대로 작동하도록 tuple로 변환
            raw_data = get_kamis_category_data(target_date_str, tuple(selected_categories))
            
            if not raw_data or not raw_data.get("data", {}).get("item"):
                st.error("❌ API에서 데이터를 가져오지 못했습니다.")
                st.session_state['data_loaded'] = False
                return
            
            total_items = len(raw_data["data"]["item"])
            st.success(f"✓ {total_items}개 품목 수집 완료")
        
        with st.spinner("⚙️ 데이터 파싱 및 점수 계산 중..."):
            try:
                df_parsed = parse_kamis_data_v2(raw_data, normalize_by_unit=True)
                
                if df_parsed.empty:
                    st.error("❌ 파싱된 데이터가 없습니다.")
                    st.warning("💡 가능한 원인:")
                    st.warning("- 모든 품목의 당일 가격이 없거나")
                    st.warning("- 과거 가격이 4개 이상 결측인 품목만 있어서 필터링되었을 수 있습니다.")
                    st.info(f"📊 수집된 원본 데이터: {total_items}개 품목")
                    st.session_state['data_loaded'] = False
                    return
            except Exception as e:
                st.error(f"❌ 파싱 중 오류 발생: {str(e)}")
                import traceback
                st.code(traceback.format_exc())
                st.session_state['data_loaded'] = False
                return
            
            st.session_state['df_parsed'] = df_parsed
            st.session_state['query_date'] = target_date_str  # 조회 날짜 저장
            st.session_state['total_items'] = total_items
            st.session_state['previous_categories'] = current_categories
            st.session_state['data_loaded'] = True  # 데이터 로드 완료 플래그
            st.success(f"✓ 파싱 완료: {len(df_parsed)}개 품목")
    
    if 'df_parsed' not in st.session_state:
        st.info("👈 사이드바에서 설정 후 '데이터 불러오기' 버튼을 클릭하세요.")
        return
    
    df_parsed = st.session_state['df_parsed']
    total_items = st.session_state.get('total_items', len(df_parsed))
    
    # 엑셀 다운로드 버튼 (데이터가 성공적으로 로드된 후에만 표시)
    if st.session_state.get('data_loaded', False):
        st.markdown("---")
        st.subheader("📥 데이터 저장")
        
        # TOP 10 데이터 준비
        top_10_data = df_parsed.head(10).copy()
        
        # 필요한 컬럼만 선택
        export_columns = [
            '품목명(정제)', '품종명', '등급', '단위', '부류명',
            '당일가격', '1일전가격', '1주일전가격', '2주일전가격', 
            '1개월전가격', '1년전가격', '일평년가격',
            '1일전대비하락률(%)', '1주일전대비하락률(%)', 
            '2주일전대비하락률(%)', '1개월전대비하락률(%)', 
            '1년전대비하락률(%)', '일평년대비하락률(%)',
            '종합하락률(%)', '추천점수(0-100)'
        ]
        
        # 존재하는 컬럼만 선택
        available_columns = [col for col in export_columns if col in top_10_data.columns]
        top_10_export = top_10_data[available_columns]
        
        # 엑셀 파일 생성 (메모리에)
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
            top_10_export.to_excel(writer, index=False, sheet_name='가격하락TOP10')
        
        buffer.seek(0)
        
        # 파일명 생성 (세션에 저장된 조회 날짜 사용 - 항상 최신 값)
        query_date = st.session_state.get('query_date', 'unknown')
        filename = f"가격하락_TOP10_{query_date}.xlsx"
        
        # 다운로드 버튼
        st.download_button(
            label="💾 TOP 10 엑셀 다운로드",
            data=buffer,
            file_name=filename,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            help="현재 표시된 상위 10개 품목을 엑셀 파일로 저장합니다.",
            key=f"download_btn_{query_date}"  # 날짜로 버튼 재생성
        )
        
        st.caption(f"📊 총 {len(df_parsed)}개 품목 중 상위 10개 (조회 날짜: {query_date})")
        st.markdown("---")
    
    # 통계 정보
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("수집된 품목", f"{total_items}개")
    with col2:
        st.metric("분석된 품목", f"{len(df_parsed)}개")
    with col3:
        removed = total_items - len(df_parsed)
        st.metric("제거된 품목", f"{removed}개", help="결측치 또는 중복")
    with col4:
        avg_score = df_parsed['추천점수(0-100)'].mean()
        st.metric("평균 추천점수", f"{avg_score:.1f}점")
    
    st.markdown("---")
    
    # 가격 하락 상위 품목 (전체 데이터에서)
    st.header(f"📉 전체 품목 중 가격 하락 상위 {top_n}개")
    st.caption("💡 모든 부류를 통합하여 가장 저렴해진 품목을 보여드립니다")
    
    top_items = df_parsed.head(top_n)
    
    # 레시피 API 초기화
    try:
        recipe_api = RecipeAPI()
    except Exception as e:
        st.error(f"❌ 레시피 API 초기화 실패: {str(e)}")
        st.warning("💡 .env 파일에 RECIPE_KEY가 설정되어 있는지 확인해주세요.")
        recipe_api = None
    
    # 각 품목별로 표시
    for idx, row in top_items.iterrows():
        rank = idx + 1
        item_name = row['품목명(정제)']
        score = row['추천점수(0-100)']
        
        # 점수 뱃지
        badge_icon, badge_text, badge_style = get_score_badge(score)
        
        st.markdown("---")
        
        # 품목 제목
        st.markdown(f"### {rank}위. {badge_icon} {item_name} (점수: {score:.1f}점)")
        
        # 가격 정보는 expander로 (독립적, 기본 닫힘)
        with st.expander(f"📊 가격 정보 보기", expanded=False):
            col1, col2 = st.columns([1, 1])
            
            with col1:
                
                # 가격 테이블
                price_data = {
                    "시점": ["당일", "1일전", "1주일전", "2주일전", "1개월전", "1년전", "일평년"],
                    "가격": [
                        f"{row['당일가격']:,}원",
                        f"{row['1일전가격']:,}원",
                        f"{row['1주일전가격']:,}원",
                        f"{row['2주일전가격']:,}원",
                        f"{row['1개월전가격']:,}원",
                        f"{row['1년전가격']:,}원",
                        f"{row['일평년가격']:,}원" if row['일평년가격'] > 0 else "-"
                    ],
                    "하락률": [
                        "-",
                        f"{row['1일전대비하락률(%)']:.1f}%",
                        f"{row['1주일전대비하락률(%)']:.1f}%",
                        f"{row['2주일전대비하락률(%)']:.1f}%",
                        f"{row['1개월전대비하락률(%)']:.1f}%",
                        f"{row['1년전대비하락률(%)']:.1f}%",
                        f"{row['일평년대비하락률(%)']:.1f}%" if row['일평년가격'] > 0 else "-"
                    ]
                }
                
                df_price = pd.DataFrame(price_data)
                st.dataframe(df_price, width='stretch', hide_index=True)
                
                # 추가 정보
                st.markdown(f"""
                **품종:** {row['품종명']}  
                **등급:** {row['등급']}  
                **단위:** {row['단위']}  
                **종합 하락률:** {row['종합하락률(%)']:.2f}%
                """)
            
            with col2:
                st.markdown("**📈 가격 변동 분석 (가중치 점수 포함)**")
                
                # 가중치 정의 (price_score_utils_v2.py와 동일)
                # 최근 가격에 더 높은 가중치 부여 (최근 1주일에 75% 집중)
                WEIGHT_1DAY = 0.40      # 1일전 (40%)
                WEIGHT_1WEEK = 0.35     # 1주일전 (35%)
                WEIGHT_2WEEKS = 0.15    # 2주일전 (15%)
                WEIGHT_1MONTH = 0.07    # 1개월전 (7%)
                WEIGHT_1YEAR = 0.03     # 1년전 (3%)
                
                # 각 기간별 가중치 적용 점수 계산
                # 하락률이 음수이므로 -1을 곱해서 점수를 양수로 전환
                score_1day = (-row['1일전대비하락률(%)']) * WEIGHT_1DAY
                score_1week = (-row['1주일전대비하락률(%)']) * WEIGHT_1WEEK
                score_2weeks = (-row['2주일전대비하락률(%)']) * WEIGHT_2WEEKS
                score_1month = (-row['1개월전대비하락률(%)']) * WEIGHT_1MONTH
                score_1year = (-row['1년전대비하락률(%)']) * WEIGHT_1YEAR
                
                # 분석 테이블
                analysis_data = {
                    "기간": ["1일전", "1주일전", "2주일전", "1개월전", "1년전", "일평년(참고)"],
                    "과거가격": [
                        f"{int(row['1일전가격']):,}원",
                        f"{int(row['1주일전가격']):,}원",
                        f"{int(row['2주일전가격']):,}원",
                        f"{int(row['1개월전가격']):,}원",
                        f"{int(row['1년전가격']):,}원",
                        f"{int(row['일평년가격']):,}원"
                    ],
                    "하락률": [
                        f"{row['1일전대비하락률(%)']:.1f}%",
                        f"{row['1주일전대비하락률(%)']:.1f}%",
                        f"{row['2주일전대비하락률(%)']:.1f}%",
                        f"{row['1개월전대비하락률(%)']:.1f}%",
                        f"{row['1년전대비하락률(%)']:.1f}%",
                        f"{row['일평년대비하락률(%)']:.1f}%"
                    ],
                    "가중점수": [
                        f"{score_1day:.2f}점",
                        f"{score_1week:.2f}점",
                        f"{score_2weeks:.2f}점",
                        f"{score_1month:.2f}점",
                        f"{score_1year:.2f}점",
                        "-"
                    ]
                }
                
                df_analysis = pd.DataFrame(analysis_data)
                st.dataframe(df_analysis, width='stretch', hide_index=True)
                
                # 종합 점수
                st.markdown(f"""
                **💯 종합 하락률:** {row['종합하락률(%)']:.2f}%  
                **⭐ 최종 추천점수:** {row['추천점수(0-100)']:.1f}점
                """)
        
        # 레시피는 expander 밖에 (독립적으로 표시)
        st.markdown("### 🍳 추천 레시피")
        
        # 레시피 검색 버튼
        session_key = f"recipes_{rank}"
        recipe_button_key = f"recipe_btn_{rank}"
        search_button = st.button(f"🔍 {item_name} 레시피 검색", key=recipe_button_key, type="primary", use_container_width=True)
        
        if search_button:
            # 레시피 검색
            if recipe_api is None:
                st.error("❌ 레시피 API를 사용할 수 없습니다. API 키를 확인해주세요.")
            else:
                with st.spinner(f"{item_name} 레시피 검색 중..."):
                    try:
                        recipes = search_recipes(recipe_api, item_name, max_results=3)
                        st.session_state[session_key] = recipes
                        if not recipes:
                            st.warning(f"😔 {item_name}에 대한 레시피를 찾지 못했습니다.")
                    except Exception as e:
                        st.error(f"❌ 레시피 검색 중 오류 발생: {str(e)}")
                        st.session_state[session_key] = []
        
        # 저장된 레시피 표시
        if session_key in st.session_state:
            recipes = st.session_state[session_key]
            
            if recipes:
                # 레시피가 있을 때만 expander로 표시 (기본 열림)
                with st.expander(f"📖 추천 레시피 보기 ({len(recipes)}개)", expanded=True):
                    # 레시피 선택 탭
                    if len(recipes) == 1:
                        selected_recipe = recipes[0]
                        st.markdown(f"#### {selected_recipe.get('recipe_name', '제목 없음')}")
                        
                        # 레시피 상세 정보 표시
                        show_recipe_detail(selected_recipe)
                    else:
                        # 여러 레시피가 있으면 탭으로 구분
                        tab_names = [f"{i+1}. {r.get('recipe_name', '레시피')[:15]}" for i, r in enumerate(recipes)]
                        tabs = st.tabs(tab_names)
                        
                        for tab, recipe in zip(tabs, recipes):
                            with tab:
                                show_recipe_detail(recipe)
            else:
                st.warning(f"😔 {item_name} 레시피를 찾지 못했습니다.")
        else:
            st.info("👆 위의 버튼을 클릭하여 레시피를 검색하세요!")
    
    # 전체 데이터 테이블
    st.markdown("---")
    st.header("📋 전체 데이터 목록")
    
    # 부류명 확인
    has_category = '부류명' in df_parsed.columns
    
    # 필터링 옵션
    col1, col2, col3 = st.columns(3)
    with col1:
        filter_score = st.slider("최소 추천점수", 0, 100, 0)
    with col2:
        filter_drop_rate = st.slider("최소 종합하락률(%)", -50, 50, -50)
    with col3:
        # 부류 필터
        if has_category:
            unique_categories = sorted(df_parsed['부류명'].dropna().unique().tolist())
            category_filter = st.multiselect(
                "부류 필터 (전체 = 선택 없음)",
                options=unique_categories,
                default=[]
            )
        else:
            category_filter = []
    
    # 필터링 적용
    df_filtered = df_parsed[
        (df_parsed['추천점수(0-100)'] >= filter_score) &
        (df_parsed['종합하락률(%)'] >= filter_drop_rate)
    ]
    
    # 부류 필터 적용
    if category_filter and has_category:
        df_filtered = df_filtered[df_filtered['부류명'].isin(category_filter)]
    
    st.dataframe(df_filtered, width='stretch', hide_index=True)
    
    # 통계 정보
    if category_filter:
        st.info(f"📊 선택된 부류: {', '.join(category_filter)} | 표시된 품목: {len(df_filtered)}개")
    else:
        st.info(f"📊 전체 부류 | 표시된 품목: {len(df_filtered)}개")
    
    # 푸터
    st.markdown("---")
    st.markdown("""
    <div style='text-align: center; color: gray; font-size: 12px;'>
    💡 데이터 출처: KAMIS (한국농수산식품유통공사)<br>
    🍳 레시피 출처: 농촌진흥청 농식품종합정보시스템
    </div>
    """, unsafe_allow_html=True)


# -----------------------------------------------
# ✅ 실행
# -----------------------------------------------
if __name__ == "__main__":
    main()

