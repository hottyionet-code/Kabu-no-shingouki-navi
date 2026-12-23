import json
import os
from datetime import datetime, timedelta
import requests

API_KEY = os.environ.get("JQUANTS_API_KEY")


def pick_list(payload, *keys):
    if not isinstance(payload, dict):
        return []
    for k in keys:
        val = payload.get(k)
        if isinstance(val, list):
            return val
    return []


def main():
    if not API_KEY:
        raise RuntimeError("環境変数 JQUANTS_API_KEY が設定されていません。")

    headers = {"x-api-key": API_KEY}

    # 1. 銘柄マスタ確認
    res_info = requests.get(
        "https://api.jquants.com/v2/equities/master",
        headers=headers,
        timeout=30,
    )
    print("MASTER status:", res_info.status_code)
    res_info.raise_for_status()
    info_json = res_info.json()
    print("MASTER keys:", list(info_json.keys()) if isinstance(info_json, dict) else type(info_json))
    info_list = pick_list(info_json, "data", "info")
    print("MASTER count:", len(info_list))
    if info_list:
        print("MASTER sample:", info_list[0])

    # 2. 株価確認（まずは直近〜150日くらいまで広めに確認）
    today = datetime.now()
    found_date = ""
    for days_ago in list(range(0, 15)) + [30, 60, 85, 90, 95, 100, 110, 120, 130]:
        d_str = (today - timedelta(days=days_ago)).strftime("%Y%m%d")
        res_q = requests.get(
            "https://api.jquants.com/v2/equities/bars/daily",
            params={"date": d_str},
            headers=headers,
            timeout=30,
        )
        if res_q.status_code != 200:
            print(f"BARS {d_str}: status={res_q.status_code} body={res_q.text[:200]}")
            continue
        q_json = res_q.json()
        rows = pick_list(q_json, "data", "daily_quotes")
        print(f"BARS {d_str}: keys={list(q_json.keys()) if isinstance(q_json, dict) else type(q_json)} count={len(rows)}")
        if rows:
            print("BARS sample:", rows[0])
            found_date = d_str
            break

    with open("stocks.json", "w", encoding="utf-8") as f:
        json.dump({"updated_at": found_date, "total_count": 0, "stocks": []}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
