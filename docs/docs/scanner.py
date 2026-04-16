#!/usr/bin/env python3
"""
정배열 + EMA20/50 데드크로스 스캐너 (GitHub Actions 용)
결과를 docs/result.json 으로 저장 → GitHub Pages 로 서빙
"""
import json, os
from datetime import datetime, timedelta
import pandas as pd
from pykrx import stock
from tqdm import tqdm

MARKET_CAP_THRESHOLD = 300_000_000_000
SLOPE_LOOKBACK = 5
END_DATE   = datetime.today().strftime("%Y%m%d")
START_DATE = (datetime.today() - timedelta(days=1400)).strftime("%Y%m%d")

def ema(s, p):
    return s.ewm(span=p, adjust=False).mean()

def is_upward(s, n=SLOPE_LOOKBACK):
    return len(s) >= n+1 and float(s.iloc[-1]) > float(s.iloc[-(n+1)])

def dead_cross(e20, e50):
    return (len(e20) >= 2 and
            float(e20.iloc[-2]) >= float(e50.iloc[-2]) and
            float(e20.iloc[-1])  < float(e50.iloc[-1]))

def main():
    print(f"[스캐너] 기준일: {END_DATE}")
    results, errors = [], []

    frames = []
    for mkt in ["KOSPI", "KOSDAQ"]:
        try:
            df = stock.get_market_cap(END_DATE, market=mkt)
            if df.empty:
                prev = stock.get_nearest_business_day_in_a_week(END_DATE)
                df = stock.get_market_cap(prev, market=mkt)
            df = df[df["시가총액"] >= MARKET_CAP_THRESHOLD].copy()
            df["시장"] = mkt
            frames.append(df[["시가총액","시장"]])
            print(f"  {mkt}: {len(df)}개")
        except Exception as e:
            print(f"  {mkt} 조회 오류: {e}")

    if not frames:
        print("종목 목록 조회 실패")
        return

    univ = pd.concat(frames)
    print(f"  총 {len(univ)}개 종목 스캔 시작")

    for ticker in tqdm(univ.index.tolist(), ncols=70):
        try:
            df = stock.get_market_ohlcv(START_DATE, END_DATE, ticker)
            if df is None or len(df) < 650:
                continue
            c = df["종가"].astype(float)
            e20=ema(c,20); e50=ema(c,50); e100=ema(c,100); e200=ema(c,200); e600=ema(c,600)

            if not (float(e50.iloc[-1])>float(e100.iloc[-1])>float(e200.iloc[-1])>float(e600.iloc[-1])):
                continue
            if not (is_upward(e50) and is_upward(e100) and is_upward(e200) and is_upward(e600)):
                continue
            if not dead_cross(e20, e50):
                continue

            results.append({
                "ticker":       ticker,
                "name":         stock.get_market_ticker_name(ticker),
                "market":       str(univ.loc[ticker,"시장"]),
                "price":        int(c.iloc[-1]),
                "market_cap":   int(univ.loc[ticker,"시가총액"]),
                "market_cap_b": round(int(univ.loc[ticker,"시가총액"])/1e8),
                "ema20":        round(float(e20.iloc[-1])),
                "ema50":        round(float(e50.iloc[-1])),
                "ema100":       round(float(e100.iloc[-1])),
                "ema200":       round(float(e200.iloc[-1])),
                "ema600":       round(float(e600.iloc[-1])),
                "scan_date":    END_DATE,
            })
        except Exception as e:
            errors.append({"ticker": ticker, "error": str(e)})

    payload = {
        "scan_date":       END_DATE,
        "threshold_cap_b": 3000,
        "count":           len(results),
        "conditions": [
            "EMA50 > EMA100 > EMA200 > EMA600 (정배열)",
            "EMA 50/100/200/600 최근 5일 우상향",
            "EMA20이 EMA50 데드크로스"
        ],
        "results": sorted(results, key=lambda x: x["market_cap"], reverse=True),
    }

    os.makedirs("docs", exist_ok=True)
    with open("docs/result.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"\n완료: {len(results)}개 통과  /  오류 {len(errors)}개")
    print("docs/result.json 저장 완료")

if __name__ == "__main__":
    main()
