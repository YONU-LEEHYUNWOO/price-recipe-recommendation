"""
식약처 COOKRCP01 (조리식품 레시피 DB) API 호출 및 파싱 모듈
레시피 데이터 수집
"""
import os
import requests
from typing import List, Dict, Optional
from dotenv import load_dotenv
import time

load_dotenv()

RECIPE_KEY = os.getenv('RECIPE_KEY')


class RecipeAPI:
    """식약처 레시피 API 호출 클래스"""
    
    BASE_URL = "http://openapi.foodsafetykorea.go.kr/api"
    SERVICE_NAME = "COOKRCP01"  # 조리식품 레시피 DB
    
    def __init__(self):
        """API 초기화"""
        if not RECIPE_KEY:
            raise ValueError("RECIPE_KEY가 .env 파일에 설정되어 있어야 합니다.")
        self.key = RECIPE_KEY
    
    def get_recipe_list(self, start_idx: int = 1, end_idx: int = 100) -> Dict:
        """
        레시피 목록 조회
        
        Args:
            start_idx: 시작 인덱스
            end_idx: 종료 인덱스 (최대 1000)
        
        Returns:
            API 응답 데이터
        """
        url = f"{self.BASE_URL}/{self.key}/{self.SERVICE_NAME}/json/{start_idx}/{end_idx}"
        
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            # 🔹 API 에러 체크
            if self.SERVICE_NAME in data:
                service_data = data[self.SERVICE_NAME]
                if isinstance(service_data, dict) and 'RESULT' in service_data:
                    result = service_data['RESULT']
                    if isinstance(result, dict):
                        error_code = result.get('CODE', '')
                        error_msg = result.get('MSG', '')
                        
                        # 에러가 있는 경우 경고 출력
                        if error_code and error_code != 'INFO-000':
                            print(f"[Recipe API] ⚠️ API 응답 에러: {error_code} - {error_msg}")
                            # 호출 한도 초과인 경우
                            if 'INFO-300' in error_code or '초과' in error_msg:
                                print(f"[Recipe API] ❌ API 호출 한도 초과! 오늘은 더 이상 호출할 수 없습니다.")
                        else:
                            print(f"[Recipe API] 레시피 {start_idx}~{end_idx} 조회 성공")
                else:
                    print(f"[Recipe API] 레시피 {start_idx}~{end_idx} 조회 성공")
            else:
                print(f"[Recipe API] 레시피 {start_idx}~{end_idx} 조회 성공")
            
            return data
            
        except requests.exceptions.RequestException as e:
            print(f"[Recipe API] 요청 오류: {e}")
            return {}
        except Exception as e:
            print(f"[Recipe API] 파싱 오류: {e}")
            return {}
    
    def search_by_ingredient(self, ingredient_name: str, 
                            start_idx: int = 1, end_idx: int = 100) -> Dict:
        """
        재료명으로 레시피 검색
        
        Args:
            ingredient_name: 재료명 (예: "대파", "감자")
            start_idx: 시작 인덱스
            end_idx: 종료 인덱스
        
        Returns:
            API 응답 데이터
        """
        url = f"{self.BASE_URL}/{self.key}/{self.SERVICE_NAME}/json/{start_idx}/{end_idx}"
        
        # API에 따라 파라미터가 다를 수 있음 (실제 API 문서 확인 필요)
        # 예시: 재료명이 레시피명이나 재료 상세에 포함된 경우 검색
        params = {}
        
        # 실제 API 스펙에 맞게 수정 필요
        # 일부 API는 URL에 파라미터를 포함하거나 POST 방식을 사용할 수 있음
        
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            print(f"[Recipe API] '{ingredient_name}' 재료로 검색 성공")
            return data
            
        except requests.exceptions.RequestException as e:
            print(f"[Recipe API] 검색 요청 오류: {e}")
            return {}
        except Exception as e:
            print(f"[Recipe API] 검색 파싱 오류: {e}")
            return {}
    
    def parse_recipe_data(self, api_response: Dict) -> List[Dict]:
        """
        API 응답 데이터를 파싱하여 레시피 정보 리스트로 변환
        
        Args:
            api_response: API 응답 딕셔너리
        
        Returns:
            레시피 정보 리스트
        """
        recipe_list = []
        
        if not api_response:
            print(f"[Recipe API] ⚠️ API 응답이 비어있습니다.")
            return recipe_list
        
        try:
            # API 응답 구조에 따라 파싱 (실제 구조에 맞게 수정 필요)
            # 예상 구조: COOKRCP01 -> row (리스트)
            root_key = self.SERVICE_NAME
            if root_key not in api_response:
                # 다른 키 이름일 수 있음
                root_key = list(api_response.keys())[0] if api_response else None
                if root_key:
                    print(f"[Recipe API] ⚠️ 예상 키 '{self.SERVICE_NAME}'가 없어 '{root_key}'를 사용합니다.")
            
            if not root_key:
                print(f"[Recipe API] ⚠️ API 응답에서 유효한 키를 찾을 수 없습니다. 응답 키: {list(api_response.keys())}")
                return recipe_list
            
            data = api_response[root_key]
            
            # 🔹 API 응답 구조 확인 및 디버깅
            print(f"[Recipe API] 디버깅 - data 타입: {type(data)}")
            if isinstance(data, dict):
                print(f"[Recipe API] 디버깅 - data 키: {list(data.keys())}")
            
            # 🔹 API 에러 체크 및 데이터 추출
            items = []
            
            # data에서 직접 'row' 키 확인 (가장 일반적인 구조)
            if isinstance(data, dict):
                # 먼저 data에 'row'가 있는지 확인
                if 'row' in data:
                    items = data['row']
                    print(f"[Recipe API] 'row' 키에서 데이터를 찾았습니다. (data 직접)")
                
                # RESULT가 있으면 에러 메시지 확인 (하지만 row는 이미 위에서 가져옴)
                if 'RESULT' in data:
                    result_data = data['RESULT']
                
                    # 에러 메시지 확인
                    if isinstance(result_data, dict):
                        error_code = result_data.get('CODE', '')
                        error_msg = result_data.get('MSG', '')
                        
                        print(f"[Recipe API] 디버깅 - RESULT 키: {list(result_data.keys())}")
                        print(f"[Recipe API] 디버깅 - error_code: {error_code}, error_msg: {error_msg}")
                        
                        # 에러가 있는 경우 (호출 한도 초과 등)
                        if error_code and error_code != 'INFO-000':  # INFO-000은 정상
                            print(f"[Recipe API] ⚠️ API 에러 발생: {error_code} - {error_msg}")
                            # data의 row가 없고 RESULT에 row가 있을 수도 있음
                            if not items:
                                items = result_data.get('row', [])
                            if not items:
                                print(f"[Recipe API] ⚠️ 에러 응답에 데이터가 없습니다.")
                                return recipe_list  # 에러이고 데이터도 없으면 빈 리스트 반환
                
                # 여전히 items가 없으면 다른 키 확인
                if not items:
                    print(f"[Recipe API] ⚠️ 'row' 키가 없습니다. 다른 키 확인 중...")
                    for key in ['item', 'items', 'data', 'list']:
                        if key in data:
                            items = data[key]
                            print(f"[Recipe API] '{key}' 키에서 데이터를 찾았습니다.")
                            break
            
            # 디버깅: items 개수 확인
            if isinstance(items, list):
                print(f"[Recipe API] 파싱된 레시피 개수: {len(items)}개")
                if len(items) > 0:
                    print(f"[Recipe API] 디버깅 - 첫 번째 아이템 키: {list(items[0].keys())[:5] if isinstance(items[0], dict) else 'N/A'}")
            else:
                print(f"[Recipe API] ⚠️ 'row'가 리스트가 아닙니다. 타입: {type(items)}")
                if items:
                    print(f"[Recipe API] 디버깅 - items 내용: {str(items)[:200]}")
                items = []
            
            # 단일 객체인 경우 리스트로 변환
            if not isinstance(items, list):
                items = [items]
            
            for item in items:
                if not isinstance(item, dict):
                    continue
                
                # 필드명 매핑 (실제 API 응답 필드명 확인 필요)
                # 샘플 데이터 기준: 일련번호, 메뉴명, 조리방법, 요리종류, 재료정보, 만드는법_01~20, 만드는법_이미지_01~20
                # 기존 필드명도 함께 지원 (RCP_SEQ, RCP_NM 등)
                recipe_info = {
                    'recipe_code': item.get('일련번호') or item.get('RCP_SEQ', '') or str(item.get('RCP_SEQ', '')),
                    'recipe_name': item.get('메뉴명') or item.get('RCP_NM', ''),
                    'recipe_type': item.get('조리방법') or item.get('요리종류') or item.get('RCP_PAT2', '') or item.get('RCP_WAY2', ''),
                    'img_url': item.get('이미지경로(대)') or item.get('이미지경로(소)') or item.get('ATT_FILE_NO_MAIN', '') or item.get('ATT_FILE_NO_MK', ''),
                    'instructions': self._parse_instructions(item),
                    'instruction_steps': self._parse_instruction_steps(item),  # 단계별 텍스트+이미지
                    'ingredients_raw': item.get('재료정보') or item.get('RCP_PARTS_DTLS', ''),
                    'ingredients': self._parse_ingredients(item.get('재료정보') or item.get('RCP_PARTS_DTLS', '')),
                    'calories': item.get('열량') or item.get('INFO_ENG', ''),
                    'carbohydrate': item.get('탄수화물') or item.get('INFO_CAR', ''),
                    'protein': item.get('단백질') or item.get('INFO_PRO', ''),
                    'fat': item.get('지방') or item.get('INFO_FAT', ''),
                    'sodium': item.get('나트륨') or item.get('INFO_NA', ''),
                    'cooking_time': item.get('RCP_NA_TIP', ''),
                }
                
                recipe_list.append(recipe_info)
        
        except Exception as e:
            print(f"[Recipe API] 파싱 중 오류: {e}")
        
        return recipe_list
    
    def _parse_instructions(self, item: Dict) -> str:
        """
        조리법 정보 파싱 (텍스트만)
        
        Args:
            item: 레시피 아이템 딕셔너리
        
        Returns:
            조리법 텍스트
        """
        instructions = []
        
        # 조리 순서: 만드는법_01~20 또는 MANUAL01~20 형식
        for i in range(1, 21):  # 최대 20단계까지
            # 한글 필드명 우선 확인
            step_key_kr = f'만드는법_{i:02d}'  # 만드는법_01, 만드는법_02, ...
            step_key_en = f'MANUAL{i:02d}'  # MANUAL01, MANUAL02, ...
            
            step = item.get(step_key_kr, '') or item.get(step_key_en, '')
            
            # 유효한 텍스트가 있는 경우만 추가
            if step and str(step).strip() and str(step).strip() not in ['-', '']:
                instructions.append(f"{i}. {str(step).strip()}")
        
        return '\n'.join(instructions)
    
    def _parse_instruction_steps(self, item: Dict) -> List[Dict]:
        """
        조리법 단계별 정보 파싱 (텍스트 + 이미지)
        
        식약처 API 필드명:
        - 만드는법_01~20 또는 MANUAL01~20: 조리 단계 설명
        - 만드는법_이미지_01~20 또는 MANUAL_IMG01~20: 조리 단계 이미지 URL
        
        Args:
            item: 레시피 아이템 딕셔너리
        
        Returns:
            단계별 정보 리스트 [{'step': 1, 'text': '...', 'img_url': '...'}, ...]
        """
        steps = []
        
        # 만드는법_01~20 또는 MANUAL01~30 파싱
        for i in range(1, 31):  # 최대 30단계까지 (혹시 모를 확장 대비)
            # 한글 필드명 우선 확인
            step_key_kr = f'만드는법_{i:02d}'      # 만드는법_01, 만드는법_02, ...
            img_key_kr = f'만드는법_이미지_{i:02d}' # 만드는법_이미지_01, 만드는법_이미지_02, ...
            
            # 영문 필드명 (기존)
            step_key_en = f'MANUAL{i:02d}'      # MANUAL01, MANUAL02, ...
            img_key_en = f'MANUAL_IMG{i:02d}'   # MANUAL_IMG01, MANUAL_IMG02, ...
            
            step_text = item.get(step_key_kr, '') or item.get(step_key_en, '')
            step_img = item.get(img_key_kr, '') or item.get(img_key_en, '')
            
            # 유효한 텍스트가 있는 경우만 추가
            if step_text and str(step_text).strip() and str(step_text).strip() not in ['-', '']:
                # 이미지 URL 정리 (빈 값이나 '-'는 빈 문자열로)
                img_url = str(step_img).strip() if step_img and str(step_img).strip() not in ['-', ''] else ''
                
                steps.append({
                    'step': len(steps) + 1,  # 순차적으로 1, 2, 3... 부여
                    'manual_field': i,  # 원본 API 필드 번호 (참고용)
                    'text': str(step_text).strip(),
                    'img_url': img_url
                })
        
        return steps
    
    def _parse_ingredients(self, ingredients_str: str) -> List[str]:
        """
        재료 문자열을 리스트로 파싱
        
        Args:
            ingredients_str: 재료 문자열 (예: "대파 1대, 감자 2개, 양파 1/2개")
        
        Returns:
            재료 리스트
        """
        if not ingredients_str:
            return []
        
        # 쉼표나 줄바꿈으로 구분된 재료 파싱
        ingredients = []
        
        # 쉼표로 분리
        parts = ingredients_str.replace('\n', ',').split(',')
        
        for part in parts:
            part = part.strip()
            if part:
                ingredients.append(part)
        
        return ingredients
    
    def collect_all_recipes(self, max_recipes: int = 1000) -> List[Dict]:
        """
        모든 레시피 수집 (페이지네이션 처리)
        
        Args:
            max_recipes: 최대 수집할 레시피 수
        
        Returns:
            레시피 정보 리스트
        """
        all_recipes = []
        start_idx = 1
        batch_size = 100  # API 제한에 따라 조정
        
        while len(all_recipes) < max_recipes:
            end_idx = min(start_idx + batch_size - 1, start_idx + batch_size - 1)
            
            print(f"[Recipe API] 레시피 {start_idx}~{end_idx} 수집 중...")
            
            response = self.get_recipe_list(start_idx, end_idx)
            recipes = self.parse_recipe_data(response)
            
            if not recipes:
                break
            
            all_recipes.extend(recipes)
            
            if len(recipes) < batch_size:
                break
            
            start_idx = end_idx + 1
            
            # API 호출 제한을 고려한 딜레이
            time.sleep(0.5)
        
        return all_recipes[:max_recipes]


if __name__ == "__main__":
    # 테스트 실행
    try:
        api = RecipeAPI()
        print("Recipe API 초기화 성공")
        
        # 레시피 목록 조회 테스트
        print("\n레시피 목록 조회 테스트 (1~10)...")
        response = api.get_recipe_list(1, 10)
        recipes = api.parse_recipe_data(response)
        
        print(f"\n수집된 레시피: {len(recipes)}개")
        if recipes:
            print("\n첫 번째 레시피 샘플:")
            for key, value in recipes[0].items():
                if isinstance(value, list):
                    print(f"  {key}: {value[:3]}...")  # 리스트는 처음 3개만
                elif isinstance(value, str) and len(value) > 100:
                    print(f"  {key}: {value[:100]}...")  # 긴 문자열은 앞부분만
                else:
                    print(f"  {key}: {value}")
    
    except Exception as e:
        print(f"오류 발생: {e}")

