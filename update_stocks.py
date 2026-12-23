import json
import os
from datetime import datetime, timedelta
import requests

# GitHub Secrets から V2 用の API キーを読み込む
API_KEY = os.environ.get("JQUANTS_API_KEY")


def judge_signal(change_rate):
    # シンプルで子どもにも分かりやすい判定ルール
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


def main():
    if not API_KEY:
        raise RuntimeError("環境変数 JQUANTS_API_KEY が設定されていません。")

    headers = {"x-api-key": API_KEY}

    # 1. 上場銘柄マスタを取得（V2）
    res_info = requests.get(
        "https://api.jquants.com/v2/equities/master",
        headers=headers,
        timeout=30,
    )
    res_info.raise_for_status()
    info_list = pick_list(res_info.json(), "data", "info")
    companies = {}
    for item in info_list:
        code = item.get("Code") or item.get("code")
        if code:
            companies[str(code)] = item

    # 2. 最新の株価データを取得（V2）
    today = datetime.now()
    quotes = []
    target_date = ""

    for days_ago in [0, 1, 2, 3, 85, 90, 95, 100]:
        d_str = (today - timedelta(days=days_ago)).strftime("%Y%m%d")
        res_q = requests.get(
            "https://api.jquants.com/v2/equities/bars/daily",
            params={"date": d_str},
            headers=headers,
            timeout=30,
        )
        if res_q.status_code == 200:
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
        if not open_p or not close_p or float(open_p) == 0:
            continue

        open_f = float(open_p)
        close_f = float(close_p)
        change_rate = round(((close_f - open_f) / open_f) * 100, 2)
        signal, label, reason = judge_signal(change_rate)

        name = comp.get("CompanyName") or comp.get("CoName") or ""
        sector = (
            comp.get("Sector17CodeName")
            or comp.get("S17Nm")
            or comp.get("S17")
            or "その他"
        )
        market = (
            comp.get("MarketCodeName")
            or comp.get("MktNm")
            or comp.get("Mkt")
            or ""
        )

        output_list.append({
            "code": code[:4],
            "name": name,
            "sector": sector,
            "market": market,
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

