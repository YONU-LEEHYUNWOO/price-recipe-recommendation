"""
레시피 API 디버깅 스크립트
API가 제대로 작동하는지 확인
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

RECIPE_KEY = os.getenv('RECIPE_KEY')

print("=" * 60)
print("레시피 API 디버깅 테스트")
print("=" * 60)

# 1. API 키 확인
print(f"\n[1단계] API 키 확인")
if not RECIPE_KEY:
    print("❌ RECIPE_KEY가 .env 파일에 없습니다!")
    print("   .env 파일에 RECIPE_KEY=your_key 형식으로 추가하세요.")
    exit(1)
else:
    print(f"✅ API 키 존재: {RECIPE_KEY[:10]}...")

# 2. API 호출 테스트
print(f"\n[2단계] API 호출 테스트")
BASE_URL = "http://openapi.foodsafetykorea.go.kr/api"
SERVICE_NAME = "COOKRCP01"
url = f"{BASE_URL}/{RECIPE_KEY}/{SERVICE_NAME}/json/1/10"

print(f"요청 URL: {url}")

try:
    response = requests.get(url, timeout=30)
    print(f"응답 상태 코드: {response.status_code}")
    
    if response.status_code != 200:
        print(f"❌ HTTP 오류: {response.status_code}")
        print(f"응답 내용: {response.text[:500]}")
        exit(1)
    
    # JSON 파싱
    try:
        data = response.json()
        print(f"✅ JSON 파싱 성공")
        
        # 응답 구조 확인
        print(f"\n[3단계] 응답 구조 확인")
        print(f"응답 키 목록: {list(data.keys())}")
        
        # COOKRCP01 키 확인
        if SERVICE_NAME in data:
            cookrcp_data = data[SERVICE_NAME]
            print(f"✅ {SERVICE_NAME} 키 존재")
            
            if isinstance(cookrcp_data, dict):
                print(f"   하위 키: {list(cookrcp_data.keys())}")
                
                # row 데이터 확인
                if 'row' in cookrcp_data:
                    rows = cookrcp_data['row']
                    if isinstance(rows, list):
                        print(f"✅ row 데이터 발견: {len(rows)}개 레시피")
                        
                        if len(rows) > 0:
                            print(f"\n[4단계] 첫 번째 레시피 샘플")
                            first_recipe = rows[0]
                            print(f"   레시피 키 목록: {list(first_recipe.keys())[:10]}...")
                            print(f"   레시피명: {first_recipe.get('RCP_NM', 'N/A')}")
                            print(f"   재료: {first_recipe.get('RCP_PARTS_DTLS', 'N/A')[:50]}...")
                        else:
                            print("⚠️ row 리스트가 비어있습니다.")
                    else:
                        print(f"⚠️ row가 리스트가 아닙니다. 타입: {type(rows)}")
                        print(f"   내용: {rows}")
                else:
                    print("⚠️ 'row' 키가 없습니다.")
            else:
                print(f"⚠️ {SERVICE_NAME} 데이터가 딕셔너리가 아닙니다. 타입: {type(cookrcp_data)}")
        else:
            print(f"⚠️ {SERVICE_NAME} 키가 응답에 없습니다.")
            print(f"   첫 번째 키의 데이터 타입: {type(list(data.values())[0]) if data else 'N/A'}")
            
            # RESULT 키 확인
            first_key = list(data.keys())[0] if data else None
            if first_key:
                print(f"   첫 번째 키: {first_key}")
                first_data = data[first_key]
                if isinstance(first_data, dict):
                    print(f"   하위 키: {list(first_data.keys())}")
        
        # 전체 응답 구조 출력 (디버깅용)
        print(f"\n[5단계] 전체 응답 구조 (일부)")
        import json
        print(json.dumps(data, ensure_ascii=False, indent=2)[:1000])
        
    except Exception as e:
        print(f"❌ JSON 파싱 오류: {e}")
        print(f"응답 내용 (처음 500자): {response.text[:500]}")
        exit(1)
        
except requests.exceptions.RequestException as e:
    print(f"❌ 요청 오류: {e}")
    exit(1)
except Exception as e:
    print(f"❌ 예상치 못한 오류: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

print("\n" + "=" * 60)
print("테스트 완료!")
print("=" * 60)





