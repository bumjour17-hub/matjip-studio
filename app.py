import os
import re
import json
import uuid
import base64
import zipfile
import io
import time
import requests
from flask import Flask, render_template, request, jsonify, send_file, session
from anthropic import Anthropic
from card_generator import generate_all_cards

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "matjip-secret-change-in-prod")
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB

claude = Anthropic(api_key=os.getenv("CLAUDE_API_KEY"))

# 임시 세션 저장소 (메모리 기반, 간단 구현)
session_store = {}


# ─────────────────────────────────────────────
#  라우트
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/search-naver", methods=["POST"])
def search_naver():
    """네이버 지역검색 API로 가게 정보 조회"""
    data = request.json or {}
    name = data.get("name", "").strip()
    location = data.get("location", "").strip()

    if not name:
        return jsonify({"error": "가게 이름을 입력해주세요"}), 400

    naver_id = os.getenv("NAVER_CLIENT_ID")
    naver_secret = os.getenv("NAVER_CLIENT_SECRET")

    if not naver_id or not naver_secret:
        # API 키 없을 때 — 기본 정보만 반환
        return jsonify({
            "items": [{
                "title": name,
                "address": location,
                "roadAddress": location,
                "category": "음식점",
                "telephone": "",
                "link": "",
                "hours": "",
                "price": ""
            }],
            "mock": True,
            "message": "네이버 API 키가 없어 직접 입력 모드로 전환합니다."
        })

    query = f"{location} {name}".strip()
    try:
        resp = requests.get(
            "https://openapi.naver.com/v1/search/local.json",
            headers={
                "X-Naver-Client-Id": naver_id,
                "X-Naver-Client-Secret": naver_secret,
            },
            params={"query": query, "display": 5, "sort": "random"},
            timeout=5,
        )
        result = resp.json()
        # HTML 태그 제거
        for item in result.get("items", []):
            item["title"] = re.sub(r"<[^>]+>", "", item.get("title", ""))
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/analyze", methods=["POST"])
def analyze_photos():
    """Claude Vision으로 업로드된 사진 분석"""
    photos = request.files.getlist("photos")
    restaurant_info = json.loads(request.form.get("restaurant_info", "{}"))

    if not photos or all(p.filename == "" for p in photos):
        return jsonify({"error": "사진을 1장 이상 업로드해주세요"}), 400

    content = []
    photo_names = []

    for i, photo in enumerate(photos[:10]):
        raw = photo.read()
        if not raw:
            continue
        b64 = base64.standard_b64encode(raw).decode()
        mime = photo.content_type or "image/jpeg"
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": mime, "data": b64}
        })
        photo_names.append(photo.filename or f"사진{i+1}")

    if not content:
        return jsonify({"error": "사진을 읽을 수 없습니다"}), 400

    content.append({
        "type": "text",
        "text": f"""맛집 사진 {len(photo_names)}장을 분석해주세요.

가게명: {restaurant_info.get('name', '')}
위치: {restaurant_info.get('location', '')}
파일명: {', '.join(photo_names)}

아래 JSON 형식으로만 응답해주세요 (다른 텍스트 없이):
{{
  "photos": [
    {{
      "index": 1,
      "type": "외관|메뉴판|음식|인테리어|음료|디저트|기타",
      "description": "사진 한줄 설명",
      "food_name": "음식명(음식사진이면)",
      "tone": "밝음|어두움|따뜻함|차가움|중립",
      "instagram_score": 1
    }}
  ],
  "overall_tone": "전체 분위기 한줄",
  "recommended_order": [1, 2, 3],
  "cover_photo_index": 1,
  "atmosphere": "아늑한|모던|빈티지|화려한|심플|고급스러운",
  "highlights": ["포인트1", "포인트2", "포인트3"],
  "color_mood": "따뜻함|차가움|중립|밝음|어두움"
}}"""
    })

    try:
        resp = claude.messages.create(
            model="claude-opus-4-5",
            max_tokens=2000,
            messages=[{"role": "user", "content": content}]
        )
        raw_text = resp.content[0].text
        m = re.search(r"\{.*\}", raw_text, re.DOTALL)
        analysis = json.loads(m.group()) if m else {"raw": raw_text}
        return jsonify({"success": True, "analysis": analysis})
    except json.JSONDecodeError:
        return jsonify({"success": True, "analysis": {"raw": raw_text}})
    except Exception as e:
        return jsonify({"error": f"AI 분석 오류: {str(e)}"}), 500


@app.route("/api/generate", methods=["POST"])
def generate_content():
    """인스타그램 카드뉴스 + 캡션 콘텐츠 생성"""
    data = request.json or {}
    restaurant = data.get("restaurant", {})
    analysis = data.get("analysis", {})
    user_input = data.get("user_input", {})

    taste_map = {1: "별로예요", 2: "보통이에요", 3: "괜찮아요", 4: "맛있어요", 5: "최고예요!"}
    taste_label = taste_map.get(int(user_input.get("taste_rating", 4)), "맛있어요")

    prompt = f"""당신은 서울·경기권 맛집 인스타그램 계정의 콘텐츠 크리에이터입니다.
아래 정보를 바탕으로 인스타그램 카드뉴스 10장 분량의 콘텐츠와 캡션을 작성해주세요.

=== 가게 정보 ===
이름: {restaurant.get('name', '')}
위치: {restaurant.get('address') or restaurant.get('location', '')}
운영시간: {restaurant.get('hours', '정보 없음')}
가격대: {restaurant.get('price', '정보 없음')}
카테고리: {restaurant.get('category', '음식점')}

=== 방문자 평가 ===
종합 평점: {user_input.get('overall_rating', 4)}/5
맛 평가: {taste_label} ({user_input.get('taste_rating', 4)}/5)
가성비: {user_input.get('value_rating', 3)}/5
분위기: {user_input.get('atmosphere_tag', '')}
추천 메뉴: {', '.join(user_input.get('recommended_menus', []))}
한줄평: {user_input.get('one_line', '')}
추가 메모: {user_input.get('notes', '')}
재방문 의향: {user_input.get('revisit', '있음')}

=== AI 사진 분석 ===
전체 톤: {analysis.get('overall_tone', '')}
분위기 태그: {analysis.get('atmosphere', '')}
주요 포인트: {', '.join(analysis.get('highlights', []))}
사진 컬러무드: {analysis.get('color_mood', '')}

반드시 아래 JSON 형식으로만 응답하세요 (```json 블록 없이):
{{
  "cards": [
    {{
      "card_number": 1,
      "type": "cover|photo|info|review|cta",
      "title": "카드 제목",
      "subtitle": "부제목 또는 음식명",
      "body": "카드 본문 (2-3줄 이내)",
      "photo_index": 0,
      "emoji": "🍜"
    }}
  ],
  "caption": "인스타 캡션 전문 (이모지 포함, 구어체, 200자 내외)",
  "hashtags": ["맛집", "서울맛집"],
  "story_text": "스토리용 짧은 멘트 (50자 이내)"
}}

카드 구성 가이드:
1번(cover): 커버 — 강렬한 가게명 + 한줄 소개
2번(photo): 대표 음식 클로즈업 + 이름
3번(photo): 추천 메뉴2 또는 내부 분위기
4번(photo): 추천 메뉴3 또는 외관
5번(photo): 음료/디저트 또는 디테일 샷
6번(photo): 인테리어 포인트
7번(info): 가격대 + 운영시간 + 접근성
8번(info): 주소 + 주차 + 예약 정보
9번(review): 종합 별점 + 추천 포인트 3가지
10번(cta): 마무리 — 팔로우 유도 + 위치

캡션: 친근한 구어체, 이모지 자연스럽게, 해시태그는 별도 필드로
해시태그: 30개 (지역+음식종류+감성태그 균형있게)"""

    try:
        resp = claude.messages.create(
            model="claude-opus-4-5",
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}]
        )
        raw_text = resp.content[0].text
        m = re.search(r"\{.*\}", raw_text, re.DOTALL)
        content_data = json.loads(m.group()) if m else {"raw": raw_text}
        return jsonify({"success": True, "content": content_data})
    except json.JSONDecodeError:
        return jsonify({"success": True, "content": {"raw": raw_text}})
    except Exception as e:
        return jsonify({"error": f"콘텐츠 생성 오류: {str(e)}"}), 500


@app.route("/api/cards", methods=["POST"])
def make_cards():
    """PNG 카드 이미지 생성 후 ZIP 반환"""
    photos = request.files.getlist("photos")
    restaurant_info = json.loads(request.form.get("restaurant_info", "{}"))
    content_data = json.loads(request.form.get("content_data", "{}"))

    photos_bytes = []
    for p in photos[:10]:
        raw = p.read()
        if raw:
            photos_bytes.append(raw)

    try:
        images = generate_all_cards(photos_bytes, restaurant_info, content_data)

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, img in enumerate(images):
                img_buf = io.BytesIO()
                img.save(img_buf, format="PNG", quality=95)
                img_buf.seek(0)
                restaurant_name = restaurant_info.get("name", "matjip")
                safe_name = re.sub(r"[^\w가-힣]", "_", restaurant_name)
                zf.writestr(f"card_{i+1:02d}_{safe_name}.png", img_buf.read())

        zip_buf.seek(0)
        restaurant_name = restaurant_info.get("name", "카드뉴스")
        filename = f"{restaurant_name}_인스타카드.zip"
        return send_file(
            zip_buf,
            mimetype="application/zip",
            as_attachment=True,
            download_name=filename,
        )
    except Exception as e:
        return jsonify({"error": f"카드 생성 오류: {str(e)}"}), 500


# ─────────────────────────────────────────────
#  앱 실행
# ─────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("DEBUG", "False").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
