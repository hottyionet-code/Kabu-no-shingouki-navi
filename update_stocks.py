import json
import os
import re
import time
from datetime import datetime, timedelta
import requests

API_KEY = os.environ.get("JQUANTS_API_KEY")
BASE_URL = "https://api.jquants.com/v2"


def judge_signal(change_rate):
    if change_rate <= -2.0:
        return "green", "かいどきチャンス！", "いつもよりおねだんがさがって、おトクになっているかも？"
    elif change_rate >= 2.0:
        return "red", "ちょっと高いかも", "きゅうにねだんが上がったよ。あわてずにようすを見よう。"
    else:
        return "yellow", "ようす見", "いつものねだんくらい。おちついているよ。"


def pick_list(payload, *keys):
    if not isinstance(payload, dict):
        return []
    for k in keys:
        val = payload.get(k)
        if isinstance(val, list):
            return val
    return []


def request_with_retry(url, headers, params=None, max_retries=5):
    for attempt in range(max_retries):
        res = requests.get(url, headers=headers, params=params, timeout=30)
        if res.status_code == 429:
            wait = 2 * (attempt + 1)
            print(f"Rate limit (429). {wait}秒待って再試行します...")
            time.sleep(wait)
            continue
        return res
    return res


def main():
    if not API_KEY:
        raise RuntimeError("環境変数 JQUANTS_API_KEY が設定されていません。")

    headers = {"x-api-key": API_KEY}

    # 1. 上場銘柄マスタを取得
    res_info = request_with_retry(f"{BASE_URL}/equities/master", headers=headers)
    res_info.raise_for_status()
    info_list = pick_list(res_info.json(), "data", "info")

    companies = {}
    for item in info_list:
        code = item.get("Code") or item.get("code")
        if code:
            companies[str(code)] = item

    # 2. 購読上限（ログから 2026-09-30 を基準にし、ダメならさかのぼる）
    start_date = datetime(2026, 9, 30)
    quotes = []
    target_date = ""

    for offset in range(0, 15):
        d = start_date - timedelta(days=offset)
        d_str = d.strftime("%Y%m%d")
        time.sleep(1.2)  # 429防止の待機

        res_q = request_with_retry(
            f"{BASE_URL}/equities/bars/daily",
            headers=headers,
            params={"date": d_str},
        )

        if res_q.status_code == 400:
            # もし別の終了日が案内されていればそこに合わせる
            m = re.search(r"~\s*(\d{4}-\d{2}-\d{2})", res_q.text)
            if m and offset == 0:
                parsed = datetime.strptime(m.group(1), "%Y-%m-%d")
                if parsed < start_date:
                    start_date = parsed
            continue

        if res_q.status_code != 200:
            print(f"BARS {d_str}: status={res_q.status_code}")
            continue

        rows = pick_list(res_q.json(), "data", "daily_quotes")
        if rows:
            quotes = rows
            target_date = d_str
            break

    output_list = []
    for q in quotes:
        raw_code = q.get("Code") or q.get("code")
        if not raw_code:
            continue
        code = str(raw_code)
        comp = companies.get(code)
        if not comp:
            continue

        open_p = q.get("Open") if q.get("Open") is not None else q.get("O")
        close_p = q.get("Close") if q.get("Close") is not None else q.get("C")
        if open_p is None or close_p is None or float(open_p) == 0:
            continue

        open_f = float(open_p)
        close_f = float(close_p)
        change_rate = round(((close_f - open_f) / open_f) * 100, 2)
        signal, label, reason = judge_signal(change_rate)

        output_list.append({
            "code": code[:4],
            "name": comp.get("CoName") or comp.get("CompanyName") or "",
            "sector": comp.get("S17Nm") or comp.get("Sector17CodeName") or "その他",
            "market": comp.get("MktNm") or comp.get("MarketCodeName") or "",
            "price": int(round(close_f)),
            "change": change_rate,
            "signal": signal,
            "label": label,
            "reason": reason,
        })

    result = {
        "updated_at": target_date,
        "total_count": len(output_list),
        "stocks": output_list,
    }

    with open("stocks.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"更新完了！ {target_date} のデータ {len(output_list)}社 を保存しました。")


if __name__ == "__main__":
    main()
