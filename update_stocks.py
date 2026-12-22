import json
import os
import requests
from datetime import datetime, timedelta

# GitHubの金庫（Secrets）から認証情報を読み込む
EMAIL = os.environ.get("JQUANTS_EMAIL")
PASSWORD = os.environ.get("JQUANTS_PASSWORD")

def get_id_token():
    # 1. リフレッシュトークンを取得
    r_auth = requests.post(
        "https://api.jquants.com/v1/token/auth_user",
        json={"mailaddress": EMAIL, "password": PASSWORD}
    )
    r_auth.raise_for_status()
    refresh_token = r_auth.json()["refreshToken"]

    # 2. IDトークンを取得
    r_refresh = requests.post(
        f"https://api.jquants.com/v1/token/auth_refresh?refreshtoken={refresh_token}"
    )
    r_refresh.raise_for_status()
    return r_refresh.json()["idToken"]

def judge_signal(change_rate):
    # シンプルで子どもにも分かりやすい判定ルール
    if change_rate <= -2.0:
        return "green", "かいどきチャンス！", "いつもよりおねだんがさがって、おトクになっているかも？"
    elif change_rate >= 2.0:
        return "red", "ちょっと高いかも", "きゅうにねだんが上がったよ。あわてずにようすを見よう。"
    else:
        return "yellow", "ようす見", "いつものねだんくらい。おちついているよ。"

def main():
    token = get_id_token()
    headers = {"Authorization": f"Bearer {token}"}

    # 1. 日本の全上場会社のリストを取得
    res_info = requests.get("https://api.jquants.com/v1/listed/info", headers=headers)
    res_info.raise_for_status()
    companies = {item["Code"]: item for item in res_info.json().get("info", [])}

    # 2. 最新の株価データを取得（無料プランの制限を考慮し、直近で取得できる日を探す）
    # ※有料プランの場合は当日の日付から取得されます
    today = datetime.now()
    quotes = []
    target_date = ""

    # 念のため直近から130日前までさかのぼって、データがある最新日を探す
    for days_ago in [0, 1, 2, 3, 85, 90, 95, 100]:
        d_str = (today - timedelta(days=days_ago)).strftime("%Y%m%d")
        res_q = requests.get(
            f"https://api.jquants.com/v1/prices/daily_quotes?date={d_str}",
            headers=headers
        )
        if res_q.status_code == 200 and res_q.json().get("daily_quotes"):
            quotes = res_q.json()["daily_quotes"]
            target_date = d_str
            break

    output_list = []
    for q in quotes:
        code = q.get("Code")
        comp = companies.get(code)
        if not comp:
            continue

        open_p = q.get("Open")
        close_p = q.get("Close")
        if not open_p or not close_p or open_p == 0:
            continue

        # 値動きの割合（％）を計算
        change_rate = round(((close_p - open_p) / open_p) * 100, 2)
        signal, label, reason = judge_signal(change_rate)

        output_list.append({
            "code": code[:4],
            "name": comp.get("CompanyName", ""),
            "sector": comp.get("Sector17CodeName", "その他"),
            "market": comp.get("MarketCodeName", ""),
            "price": int(close_p),
            "change": change_rate,
            "signal": signal,
            "label": label,
            "reason": reason
        })

    result = {
        "updated_at": target_date,
        "total_count": len(output_list),
        "stocks": output_list
    }

    with open("stocks.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"更新完了！ {target_date} のデータ {len(output_list)}社 を保存しました。")

if __name__ == "__main__":
    main()
