"""
메인 실행 스크립트 (안정 버전)
KAMIS 가격 데이터 수집 → 가격 하락 상위 상품 추출 → 레시피 매칭 → 엑셀 저장
"""
from kamis_api import KAMISAPI
from recipe_api import RecipeAPI
import pandas as pd
import os
from datetime import datetime, timedelta


def main():
    print("\n" + "=" * 60)
    print("KAMIS 가격 데이터 수집 및 레시피 매칭 (안정 버전)")
    print("=" * 60)

    try:
        # 1. KAMIS API
        print("\n[1단계] KAMIS 가격 데이터 수집")
        kamis_api = KAMISAPI()
        print("✓ API 초기화 성공")

        today = datetime.now()
        today_str = today.strftime("%Y-%m-%d")

        # 오늘 데이터 호출
        print(f"\n오늘({today_str}) 가격 데이터 조회 중...")
        response_today = kamis_api.get_daily_price(today_str)

        if not response_today:
            print("⚠ 오늘 날짜 API 응답이 없습니다.")
            return

        # 데이터 파싱
        print("오늘 데이터 파싱 중...")
        prices_today = kamis_api.parse_price_data(response_today)

        if not prices_today:
            print("⚠ 파싱된 가격 데이터 없음")
            return

        print(f"✓ 파싱 완료: {len(prices_today)}개 상품\n")

        # 6번 API는 dpr1~dpr4만 제공됨
        for p in prices_today:
            p["current_price"] = float(p.get("dpr1", 0))
            p["price_1day_ago"] = float(p.get("dpr2", 0))
            p["price_30days_ago"] = float(p.get("dpr3", 0))
            p["price_1year_ago"] = float(p.get("dpr4", 0))

            # 변동률 계산
            if p["price_1day_ago"] > 0:
                p["change_rate_1day"] = ((p["current_price"] - p["price_1day_ago"]) / p["price_1day_ago"]) * 100
            else:
                p["change_rate_1day"] = 0

            if p["price_30days_ago"] > 0:
                p["change_rate_30days"] = ((p["current_price"] - p["price_30days_ago"]) / p["price_30days_ago"]) * 100
            else:
                p["change_rate_30days"] = 0

            if p["price_1year_ago"] > 0:
                p["change_rate_1year"] = ((p["current_price"] - p["price_1year_ago"]) / p["price_1year_ago"]) * 100
            else:
                p["change_rate_1year"] = 0

        df_prices = pd.DataFrame(prices_today)

        # 2. 가격 하락 상위 상품 찾기
        print("\n[2단계] 가격 하락 상위 상품 찾기")

        df_prices = df_prices[df_prices["change_rate_30days"].notna()].copy()

        df_prices["abs_drop"] = df_prices["change_rate_30days"].abs()
        df_prices_sorted = df_prices.sort_values("abs_drop", ascending=False)

        # 상품명 기준 중복 제거
        df_prices_sorted = df_prices_sorted.drop_duplicates(subset=["normalized_name"], keep="first")

        top_10 = df_prices_sorted.head(10)
        print(f"✓ 가격 하락 상위 {len(top_10)}개 추출\n")

        # 3. 레시피 API
        print("[3단계] 레시피 매칭")
        recipe_api = RecipeAPI()
        print("✓ 레시피 API 초기화 성공")

        result_data = []

        for idx, (_, item) in enumerate(top_10.iterrows(), 1):
            name = item["normalized_name"]
            print(f"\n[{idx}/10] {name} 레시피 찾는 중...")

            search_keyword = name.split("/")[0].strip().lower()

            recipes_found = []
            seen_codes = set()

            for start in range(1, 501, 100):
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

                    if search_keyword in r_name or search_keyword in r_ing:
                        recipes_found.append(r)
                        seen_codes.add(code)

                        if len(recipes_found) >= 3:
                            break

                if len(recipes_found) >= 3:
                    break

            # 정리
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
            row = {
                "순위": idx,
                "상품명": name,
                "단위": item.get("unit", ""),
                "현재가격": item.get("current_price", 0),
                "1일전가격": item.get("price_1day_ago", 0),
                "30일전가격": item.get("price_30days_ago", 0),
                "1년전가격": item.get("price_1year_ago", 0),
                "1일전변동률(%)": item.get("change_rate_1day", 0),
                "30일전변동률(%)": item.get("change_rate_30days", 0),
                "1년전변동률(%)": item.get("change_rate_1year", 0),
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

            result_data.append(row)

        # 4. 엑셀 저장
        print("\n[4단계] 엑셀 저장")

        df = pd.DataFrame(result_data)
        file = "recommended_products.xlsx"

        if os.path.exists(file):
            os.remove(file)

        with pd.ExcelWriter(file, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="가격하락상위10개", index=False)

        print(f"✓ 저장 완료 → {file}")

        print("\n작업 끝! 🎉")

    except Exception as e:
        print("\n❌ 오류 발생:", e)
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
