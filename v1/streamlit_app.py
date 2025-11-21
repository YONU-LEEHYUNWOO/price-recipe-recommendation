"""
Streamlit 웹 앱 - 가격 하락 품목 레시피 추천 시스템
실시간 데이터로 매일 업데이트되는 추천 시스템
"""
import streamlit as st
import pandas as pd
import requests
import re
from datetime import datetime
from price_score_utils import parse_kamis_data
from recipe_api import RecipeAPI


# -----------------------------------------------
# 🔹 페이지 설정
# -----------------------------------------------
st.set_page_config(
    page_title="가격 하락 품목 레시피 추천",
    page_icon="🥗",
    layout="wide"
)


# -----------------------------------------------
# 🔹 KAMIS API 호출 함수 (캐싱)
# -----------------------------------------------
@st.cache_data(ttl=3600)  # 1시간 캐싱
def get_kamis_data(target_date):
    """KAMIS API에서 실시간 가격 데이터 가져오기"""
    url = "http://www.kamis.or.kr/service/price/xml.do"
    params = {
        "action": "dailySalesList",
        "p_cert_key": "test",
        "p_cert_id": "test",
        "p_returntype": "json",
        "p_date": target_date
    }
    
    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"❌ API 호출 오류: {e}")
        return {}


# -----------------------------------------------
# 🔹 점수 색상/상태 함수
# -----------------------------------------------
def get_score_badge(score):
    """점수에 따라 색상 뱃지 반환 (-100 ~ +100)"""
    if score >= 60:
        return "🟢", "강력 추천", "normal"
    elif score >= 20:
        return "🟡", "추천", "normal"
    elif score >= -20:
        return "⚪", "보통", "off"
    elif score >= -60:
        return "🟠", "주의", "inverse"
    else:
        return "🔴", "비추천", "inverse"


# -----------------------------------------------
# 🔹 레시피 검색 함수 (캐싱)
# -----------------------------------------------
@st.cache_data(ttl=86400)  # 24시간 캐싱
def search_recipes(_recipe_api, item_name, max_results=3, max_search=500):
    """품목명으로 레시피 검색 (여러 개 반환)"""
    search_keyword = item_name.lower().strip()
    found_recipes_priority = []  # 우선순위 높은 레시피 (레시피명에 정확히 포함)
    found_recipes_secondary = []  # 우선순위 낮은 레시피 (재료에만 포함)
    
    for start in range(1, max_search, 100):
        end = min(start + 99, max_search)
        response = _recipe_api.get_recipe_list(start, end)
        recipes = _recipe_api.parse_recipe_data(response)
        
        if not recipes:
            break
        
        for recipe in recipes:
            recipe_name = str(recipe.get('recipe_name', '')).lower()
            ingredients_raw = str(recipe.get('ingredients_raw', '')).lower()
            
            # 단어 경계를 고려한 매칭 (공백, 쉼표, 괄호 등으로 분리)
            # 예: "배" 검색 시 "배", "배 ", " 배", "배," 등은 매칭, "양배추"는 매칭 안됨
            # 단어 경계 패턴: 시작/끝, 공백, 쉼표, 괄호 등
            pattern = r'(?:^|[\s,\(\)\[\]·])'+ re.escape(search_keyword) + r'(?:$|[\s,\(\)\[\]·])'
            
            # 1순위: 레시피명에 정확히 포함
            if re.search(pattern, recipe_name):
                if recipe not in found_recipes_priority:
                    found_recipes_priority.append(recipe)
            # 2순위: 재료에만 포함
            elif re.search(pattern, ingredients_raw):
                if recipe not in found_recipes_secondary:
                    found_recipes_secondary.append(recipe)
            
            # 우선순위 레시피만으로 충분하면 반환
            if len(found_recipes_priority) >= max_results:
                return found_recipes_priority
    
    # 우선순위 레시피 + 2순위 레시피 합쳐서 반환
    combined = found_recipes_priority + found_recipes_secondary
    if combined:
        return combined[:max_results]
    
    return None


# -----------------------------------------------
# 🔹 메인 앱
# -----------------------------------------------
def main():
    # 헤더
    st.title("🥗 가격 하락 품목 레시피 추천 시스템")
    st.markdown("**실시간 KAMIS 가격 데이터 기반 추천**")
    
    # 사이드바 - 설정
    st.sidebar.header("⚙️ 설정")
    
    # 날짜 선택
    today = datetime.now()
    selected_date = st.sidebar.date_input(
        "조회 날짜",
        value=today,
        max_value=today
    )
    date_str = selected_date.strftime("%Y-%m-%d")
    
    # 추천 개수 선택
    top_n = st.sidebar.slider("추천 품목 개수", 5, 20, 10)
    
    # 실행 버튼
    if st.sidebar.button("🔄 데이터 새로고침", type="primary"):
        st.cache_data.clear()
        st.rerun()
    
    # 정보 표시
    st.sidebar.info(f"""
    **조회 날짜:** {date_str}
    
    **데이터 출처:**
    - KAMIS (농수산물 가격)
    - 식약처 (레시피 정보)
    
    **가중치:**
    - 전날: 70%
    - 한달전: 20%
    - 1년전: 10%
    
    **점수 해석:**
    - 🟢 +60점 이상: 강력 추천
    - 🟡 +20~60점: 추천
    - ⚪ 0~20점: 보통
    
    💡 가격이 하락한 품목만 표시됩니다!
    """)
    
    # 메인 콘텐츠
    with st.spinner("📡 실시간 데이터 수집 중..."):
        # 1. KAMIS 데이터 수집
        raw_data = get_kamis_data(date_str)
        
        if not raw_data or "price" not in raw_data:
            st.error("❌ 가격 데이터를 가져올 수 없습니다.")
            return
        
        # 2. 데이터 파싱 및 점수 계산
        df_parsed = parse_kamis_data(raw_data, normalize_by_unit=True)
        
        if df_parsed.empty:
            st.error("❌ 파싱된 데이터가 없습니다.")
            return
    
    # 통계 표시
    col1, col2, col3 = st.columns(3)
    
    # 하락 품목만 필터링
    df_down = df_parsed[df_parsed["종합하락률(%)"] > 0]  # 하락 품목만
    
    with col1:
        st.metric("📦 총 품목 수", f"{len(df_parsed)}개")
    with col2:
        st.metric("📉 가격 하락 품목", f"{len(df_down)}개", delta="구매 추천", delta_color="normal")
    with col3:
        avg_drop = df_down["종합하락률(%)"].mean() if len(df_down) > 0 else 0
        st.metric("📊 평균 하락률", f"{avg_drop:.1f}%")
    
    st.divider()
    
    st.header(f"🏆 가격 하락 상위 품목 (최대 {top_n}개)")
    
    # 탭 생성 (2개: 목록/레시피)
    tab1, tab2 = st.tabs(["📋 목록 보기", "🍳 레시피 추천"])
    
    # 탭1: 목록 보기
    with tab1:
        if len(df_down) > 0:
            st.success(f"💰 **오늘 저렴해진 품목들이에요!** 총 {len(df_down)}개 품목의 가격이 하락했습니다.")
            
            # 하락 품목 상위 N개
            top_down = df_down.head(top_n)
            
            # 데이터프레임 표시
            display_columns = [
                "품목명(정제)", "단위", "추천점수(-100~+100)", 
                "종합하락률(%)", "전날대비하락률(%)", 
                "한달전대비하락률(%)", "1년전대비하락률(%)",
                "당일가격", "전날가격", "한달전가격", "1년전가격"
            ]
            
            # 점수별 색상 표시를 위한 데이터 준비
            top_down_display = top_down.copy()
            
            st.dataframe(
                top_down_display[display_columns],
                width='stretch',
                hide_index=True
            )
            
            # 상위 3개 품목 강조 표시
            st.markdown("#### 🏆 추천 Top 3")
            for idx, (_, row) in enumerate(top_down.head(3).iterrows(), 1):
                emoji, status, _ = get_score_badge(row['추천점수(-100~+100)'])
                st.success(
                    f"{emoji} **{idx}위. {row['품목명(정제)']}** - "
                    f"점수: **{row['추천점수(-100~+100)']:.1f}점** ({status}) | "
                    f"하락률: {row['종합하락률(%)']}%"
                )
            
            # 가격 절약 효과 표시
            st.info(f"""
            #### 💡 구매 TIP
            - ✅ 위 품목들은 최근 가격이 하락했어요!
            - ✅ 지금 구매하면 평소보다 저렴하게 살 수 있습니다.
            - ✅ 레시피 추천 탭에서 요리법을 확인하세요!
            """)
            
            # Excel 파일 다운로드 (한글 완벽 지원!)
            try:
                from io import BytesIO
                output = BytesIO()
                # openpyxl을 사용하여 Excel 파일 생성 (한글 완벽 지원)
                with pd.ExcelWriter(output, engine='openpyxl') as writer:
                    top_down.to_excel(writer, index=False, sheet_name='가격하락품목')
                excel_data = output.getvalue()
                
                st.download_button(
                    label="📥 Excel 파일 다운로드 (.xlsx)",
                    data=excel_data,
                    file_name=f"가격하락품목_{date_str}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    help="한글 완벽 지원 - 엑셀에서 바로 열 수 있습니다",
                    type="primary"
                )
            except ImportError:
                st.error("⚠️ Excel 저장을 위해 openpyxl 패키지 설치가 필요합니다")
                st.code("pip install openpyxl", language="bash")
                st.info("설치 후 페이지를 새로고침 해주세요.")
            except Exception as e:
                st.error(f"Excel 생성 오류: {e}")
        else:
            st.warning("😢 오늘은 가격이 하락한 품목이 없습니다.")
    
    # 탭2: 레시피 추천
    with tab2:
        # 하락 품목만 레시피 검색
        if len(df_down) > 0:
            st.success(f"💡 **가격이 하락한 {len(df_down)}개 품목**에 대한 레시피를 검색합니다. (각 품목당 최대 3개)")
            
            # Session state 초기화
            if 'recipe_results' not in st.session_state:
                st.session_state.recipe_results = None
            
            # 레시피 검색 버튼
            if st.button("🔍 레시피 검색 시작", type="primary"):
                try:
                    recipe_api = RecipeAPI()
                    
                    # 🔹 API 호출 한도 체크 (먼저 테스트 호출)
                    test_response = recipe_api.get_recipe_list(1, 1)
                    test_recipes = recipe_api.parse_recipe_data(test_response)
                    
                    # API 에러 확인
                    if not test_recipes and test_response:
                        if 'COOKRCP01' in test_response:
                            result = test_response['COOKRCP01'].get('RESULT', {})
                            if isinstance(result, dict):
                                error_code = result.get('CODE', '')
                                error_msg = result.get('MSG', '')
                                
                                if 'INFO-300' in error_code or '초과' in error_msg:
                                    st.error(f"""
                                    ❌ **API 호출 한도 초과**
                                    
                                    식약처 레시피 API의 일일 호출 한도를 초과했습니다.
                                    
                                    **해결 방법:**
                                    - 내일 다시 시도해주세요
                                    - 또는 API 키를 변경하거나 추가 키를 발급받으세요
                                    
                                    현재 상태: {error_msg}
                                    """)
                                    st.stop()
                    
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    results = []
                    
                    # 하락 품목만 검색 (상위 top_n개)
                    top_down_items = df_down.head(top_n)
                    
                    for idx, (_, row) in enumerate(top_down_items.iterrows()):
                        item_name = row['품목명(정제)']
                        
                        # 진행상황 업데이트
                        progress = (idx + 1) / len(top_down_items)
                        progress_bar.progress(progress)
                        status_text.text(f"검색 중... {idx+1}/{len(top_down_items)} - {item_name}")
                    
                        # 레시피 검색 (최대 3개)
                        recipes = search_recipes(recipe_api, item_name, max_results=3)
                        
                        if recipes:
                            # 품목당 여러 레시피 추가
                            for recipe_idx, recipe in enumerate(recipes, 1):
                                results.append({
                                    "순위": idx + 1,
                                    "품목명": item_name,
                                    "레시피번호": recipe_idx,
                                    "추천점수": row['추천점수(-100~+100)'],
                                    "종합하락률": row['종합하락률(%)'],
                                    "레시피명": recipe.get('recipe_name', '레시피 없음'),
                                    "레시피종류": recipe.get('recipe_type', ''),
                                    "재료": recipe.get('ingredients_raw', ''),
                                    "만드는법": recipe.get('instructions', ''),
                                    "단계별조리법": recipe.get('instruction_steps', []),
                                    "이미지URL": recipe.get('img_url', '')
                                })
                        else:
                            # 레시피가 없는 경우
                            results.append({
                                "순위": idx + 1,
                                "품목명": item_name,
                                "레시피번호": 1,
                                "추천점수": row['추천점수(-100~+100)'],
                                "종합하락률": row['종합하락률(%)'],
                                "레시피명": '레시피 없음',
                                "레시피종류": '',
                                "재료": '',
                                "만드는법": '',
                                "단계별조리법": [],
                                "이미지URL": ''
                            })
                    
                    progress_bar.empty()
                    status_text.empty()
                    
                    # 결과를 session_state에 저장 ✨
                    st.session_state.recipe_results = results
                    
                except Exception as e:
                    st.error(f"❌ 레시피 검색 오류: {e}")
                    import traceback
                    st.code(traceback.format_exc())
            
            # 검색 결과가 있으면 표시 ✨
            if st.session_state.recipe_results:
                results = st.session_state.recipe_results
                
                # 결과 표시
                found_count = sum(1 for r in results if r['레시피명'] != '레시피 없음')
                st.success(f"✅ 레시피 검색 완료! (총 {found_count}개 레시피 발견)")
                
                # 품목별로 그룹화
                items_dict = {}
                for result in results:
                    key = f"{result['순위']}. {result['품목명']}"
                    if key not in items_dict:
                        items_dict[key] = []
                    items_dict[key].append(result)
                
                # 품목 선택
                st.markdown("---")
                st.markdown("### 🥘 품목 선택")
                
                item_options = list(items_dict.keys())
                selected_item_key = st.selectbox(
                    "📋 보고 싶은 품목을 선택하세요:",
                    item_options,
                    format_func=lambda x: f"🏆 {x}"
                )
                
                # 선택된 품목의 레시피들
                selected_item_recipes = items_dict[selected_item_key]
                
                # 해당 품목의 레시피가 여러 개인 경우 라디오 버튼으로 선택
                if len(selected_item_recipes) > 1 and selected_item_recipes[0]['레시피명'] != '레시피 없음':
                    st.markdown("#### 🍳 레시피 선택")
                    recipe_options = [
                        f"레시피 {r['레시피번호']}: {r['레시피명']}" 
                        for r in selected_item_recipes
                    ]
                    selected_recipe_idx = st.radio(
                        "이 품목의 레시피 중 하나를 선택하세요:",
                        range(len(recipe_options)),
                        format_func=lambda x: recipe_options[x],
                        horizontal=True
                    )
                    result = selected_item_recipes[selected_recipe_idx]
                else:
                    result = selected_item_recipes[0]
                
                st.markdown("---")
                
                # 레시피 카드 영역 (배경색 박스로 강조)
                with st.container():
                    # 레시피가 없는 경우
                    if result['레시피명'] == '레시피 없음':
                        st.warning("😢 이 품목에 대한 레시피를 찾을 수 없습니다.")
                    else:
                        # 타이틀
                        st.markdown(f"## 🏆 {result['순위']}위. {result['품목명']}")
                        st.markdown(f"### {result['레시피명']}")
                        
                        # 상단: 완성사진과 기본 정보
                        col1, col2 = st.columns([1, 2])
                        
                        with col1:
                            # 대표 이미지
                            if result['이미지URL']:
                                st.image(result['이미지URL'], caption="🍽️ 완성 사진", width='stretch')
                            else:
                                st.info("📷 이미지 없음")
                        
                        with col2:
                            # 메트릭 정보
                            metric_col1, metric_col2, metric_col3 = st.columns(3)
                            
                            # 점수 색상 적용
                            emoji, status, delta_color = get_score_badge(result['추천점수'])
                            
                            with metric_col1:
                                st.metric("⭐ 추천점수", f"{result['추천점수']:.1f}", delta=status, delta_color=delta_color)
                            with metric_col2:
                                st.metric("📉 하락률", f"{result['종합하락률']:.1f}%")
                            with metric_col3:
                                if result['레시피종류']:
                                    st.metric("🍴 분류", result['레시피종류'])
                            
                            # 재료 정보
                            if result['재료']:
                                st.markdown("#### 🥘 필요한 재료")
                                # 재료를 박스로 강조
                                st.info(result['재료'])
                        
                        # 구분선
                        st.markdown("---")
                        
                        # 조리 방법 - 별도 expander로 분리하여 가독성 향상
                        instruction_steps = result.get('단계별조리법', [])
                        
                        if instruction_steps and len(instruction_steps) > 0:
                            # 단계별 조리법이 있는 경우
                            with st.expander("👨‍🍳 **조리 방법 보기** (단계별 이미지 포함)", expanded=True):
                                st.info(f"📋 총 {len(instruction_steps)}단계로 구성되어 있습니다. 각 탭을 클릭하여 단계별로 확인하세요!")
                                
                                # 단계별 탭 생성
                                tab_labels = [f"Step {step['step']}" for step in instruction_steps]
                                tabs = st.tabs(tab_labels)
                                
                                for idx, (tab, step_info) in enumerate(zip(tabs, instruction_steps)):
                                    with tab:
                                        st.markdown(f"### 🔢 {step_info['step']}단계")
                                        
                                        # 이미지와 설명을 나란히 배치
                                        if step_info.get('img_url'):
                                            img_col, text_col = st.columns([1, 1])
                                            with img_col:
                                                st.image(step_info['img_url'], caption=f"{step_info['step']}단계 사진", width='stretch')
                                            with text_col:
                                                st.markdown("#### 📝 설명")
                                                st.write(step_info['text'])
                                        else:
                                            # 이미지가 없으면 텍스트만
                                            st.markdown("#### 📝 설명")
                                            st.write(step_info['text'])
                                        
                                        # 네비게이션 힌트
                                        st.markdown("---")
                                        nav_col1, nav_col2, nav_col3 = st.columns([1, 2, 1])
                                        with nav_col1:
                                            if idx > 0:
                                                st.caption("⬅️ 이전 단계")
                                        with nav_col2:
                                            st.caption(f"🎯 현재: {idx + 1}/{len(instruction_steps)} 단계")
                                        with nav_col3:
                                            if idx < len(instruction_steps) - 1:
                                                st.caption("다음 단계 ➡️")
                        
                        elif result['만드는법']:
                            # 단계별 데이터가 없으면 기존 방식으로 표시
                            with st.expander("👨‍🍳 **조리 방법 보기**", expanded=True):
                                st.markdown("### 📝 만드는 법")
                                instructions = result['만드는법']
                                steps = instructions.split('\n')
                                for step in steps:
                                    if step.strip():
                                        st.markdown(f"- {step.strip()}")
                        else:
                            st.warning("📝 조리 방법 정보가 없습니다.")
        else:
            st.warning("⚠️ 오늘은 가격이 하락한 품목이 없어서 레시피를 검색할 수 없습니다.")


# -----------------------------------------------
# 실행
# -----------------------------------------------
if __name__ == "__main__":
    main()

