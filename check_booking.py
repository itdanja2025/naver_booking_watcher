#!/usr/bin/env python3
"""
네이버 예약 취소표/오픈 알림 스크립트 (표준 라이브러리만 사용)
- 대상: 치이카와샵 아이파크몰 용산점 (또는 config/env로 변경 가능)
- 범위: 2026-12-22 ~ 2026-12-25 (KST 기준, config/env로 변경 가능)
- 알림: ntfy (무료, iOS 앱 지원) / 선택적으로 Telegram Bot 지원
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
STATE_PATH = BASE_DIR / "state.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "business_type_id": 12,
    "business_id": "1595334",
    "biz_item_id": "8311623",
    "item_name": "치이카와샵 용산점",
    "days_start": 0,
    "days_end": 25,
    "start_date": "2026-12-22",
    "end_date": "2026-12-25",
    "ntfy_server": "https://ntfy.sh",
    "ntfy_topic": "",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "alert_on_every_run": False,
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def load_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            file_cfg = json.load(f)
            if isinstance(file_cfg, dict):
                cfg.update(file_cfg)

    env_map = {
        "NAVER_BUSINESS_TYPE_ID": ("business_type_id", int),
        "NAVER_BUSINESS_ID": ("business_id", str),
        "NAVER_BIZ_ITEM_ID": ("biz_item_id", str),
        "NAVER_ITEM_NAME": ("item_name", str),
        "DAYS_START": ("days_start", int),
        "DAYS_END": ("days_end", int),
        "START_DATE": ("start_date", str),
        "END_DATE": ("end_date", str),
        "NTFY_SERVER": ("ntfy_server", str),
        "NTFY_TOPIC": ("ntfy_topic", str),
        "TELEGRAM_BOT_TOKEN": ("telegram_bot_token", str),
        "TELEGRAM_CHAT_ID": ("telegram_chat_id", str),
        "ALERT_ON_EVERY_RUN": ("alert_on_every_run", lambda v: v.lower() in ("1", "true", "yes")),
    }
    for env_key, (cfg_key, caster) in env_map.items():
        val = os.environ.get(env_key)
        if val is not None and val != "":
            cfg[cfg_key] = caster(val)

    return cfg


def build_booking_url(cfg: dict[str, Any], date_str: str) -> str:
    return (
        f"https://booking.naver.com/booking/{cfg['business_type_id']}"
        f"/bizes/{cfg['business_id']}/items/{cfg['biz_item_id']}"
        f"?startDateTime={date_str}T00%3A00%3A00%2B09%3A00&tab=book"
    )


def fetch_json(url: str, referer: str, timeout: int = 15) -> Any:
    headers = dict(HEADERS)
    headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve_date_range(cfg: dict[str, Any], now_kst: datetime):
    s_raw = str(cfg.get("start_date") or "").strip()
    e_raw = str(cfg.get("end_date") or "").strip()
    if s_raw and e_raw:
        return datetime.fromisoformat(s_raw).date(), datetime.fromisoformat(e_raw).date()
    return (
        (now_kst + timedelta(days=int(cfg["days_start"]))).date(),
        (now_kst + timedelta(days=int(cfg["days_end"]))).date(),
    )


def check_availability(cfg: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """
    Returns:
      - daily_summary: {date_str: {"status": ..., "remaining": int, "stock": int}}
      - available_slots: [{"date": ..., "time": ..., "remaining": int, "stock": int, "url": ...}, ...]
    """
    now_kst = datetime.now(KST)
    start_date, end_date = resolve_date_range(cfg, now_kst)

    referer = f"https://booking.naver.com/booking/{cfg['business_type_id']}/bizes/{cfg['business_id']}/items/{cfg['biz_item_id']}"
    daily_url = (
        f"https://api.booking.naver.com/v3.0/businesses/{cfg['business_id']}"
        f"/biz-items/{cfg['biz_item_id']}/daily-schedules"
        f"?startDateTime={start_date.isoformat()}T00:00:00"
        f"&endDateTime={end_date.isoformat()}T23:59:59"
    )
    daily_data = fetch_json(daily_url, referer=referer)

    daily_summary: dict[str, dict[str, Any]] = {}
    available_slots: list[dict[str, Any]] = []

    cursor = start_date
    while cursor <= end_date:
        d_str = cursor.isoformat()
        info = daily_data.get(d_str)
        if not info:
            daily_summary[d_str] = {"status": "데이터없음", "remaining": 0, "stock": 0}
            cursor += timedelta(days=1)
            continue

        is_biz = bool(info.get("isBusinessDay"))
        is_sale = bool(info.get("isSaleDay"))
        stock = int(info.get("stock") or 0)
        booked = int(info.get("bookingCount") or 0)
        occupied = int(info.get("occupiedBookingCount") or 0)
        remaining = max(0, stock - booked - occupied)

        if not is_biz or not is_sale or stock <= 0:
            daily_summary[d_str] = {"status": "미오픈/휴무", "remaining": 0, "stock": stock}
            cursor += timedelta(days=1)
            continue

        if remaining <= 0:
            daily_summary[d_str] = {"status": "매진", "remaining": 0, "stock": stock}
            cursor += timedelta(days=1)
            continue

        daily_summary[d_str] = {"status": "예약가능", "remaining": remaining, "stock": stock}

        # 예약 가능한 날짜는 시간대별 잔여석 조회
        hourly_url = (
            f"https://api.booking.naver.com/v3.0/businesses/{cfg['business_id']}"
            f"/biz-items/{cfg['biz_item_id']}/hourly-schedules"
            f"?startDateTime={d_str}T00:00:00"
            f"&endDateTime={d_str}T23:59:59"
        )
        hourly_data = fetch_json(hourly_url, referer=referer)
        date_url = build_booking_url(cfg, d_str)

        has_future_slot = False
        day_remaining_future = 0
        if isinstance(hourly_data, list) and len(hourly_data) > 0:
            for slot in hourly_data:
                if not slot.get("isUnitBusinessDay") or not slot.get("isUnitSaleDay"):
                    continue
                unit_start_iso = slot.get("unitStartDateTime")
                if unit_start_iso:
                    try:
                        slot_dt = datetime.fromisoformat(str(unit_start_iso))
                        if slot_dt.tzinfo is None:
                            slot_dt = slot_dt.replace(tzinfo=KST)
                        if slot_dt <= now_kst:
                            continue
                    except ValueError:
                        pass
                u_stock = int(slot.get("unitStock") or 0)
                u_booked = int(slot.get("unitBookingCount") or 0)
                u_occ = int(slot.get("unitOccupiedBookingCount") or 0)
                u_rem = u_stock - u_booked - u_occ
                if u_rem > 0:
                    unit_time = str(slot.get("unitStartTime") or "")
                    hm = unit_time[11:16] if len(unit_time) >= 16 else unit_time
                    available_slots.append(
                        {
                            "date": d_str,
                            "time": hm or "전일",
                            "remaining": u_rem,
                            "stock": u_stock,
                            "url": date_url,
                        }
                    )
                    has_future_slot = True
                    day_remaining_future += u_rem

            if has_future_slot:
                daily_summary[d_str] = {"status": "예약가능", "remaining": day_remaining_future, "stock": stock}
            else:
                daily_summary[d_str] = {"status": "마감/지남" if cursor == now_kst.date() else "매진", "remaining": 0, "stock": stock}
        else:
            # 시간대 데이터가 없는 일자 단위 예약인 경우 폴백
            available_slots.append(
                {
                    "date": d_str,
                    "time": "일자",
                    "remaining": remaining,
                    "stock": stock,
                    "url": date_url,
                }
            )
            daily_summary[d_str] = {"status": "예약가능", "remaining": remaining, "stock": stock}

        cursor += timedelta(days=1)

    return daily_summary, available_slots


def load_state() -> dict[str, int]:
    if not STATE_PATH.exists():
        return {}
    try:
        with STATE_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("slots", {}) if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(slots: list[dict[str, Any]]) -> None:
    payload = {
        "updated_at": datetime.now(KST).isoformat(),
        "slots": {f"{s['date']} {s['time']}": s["remaining"] for s in slots},
    }
    with STATE_PATH.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def notify_ntfy(cfg: dict[str, Any], title: str, message: str, click_url: str) -> bool:
    topic = str(cfg.get("ntfy_topic") or "").strip()
    if not topic:
        return False
    server = str(cfg.get("ntfy_server") or "https://ntfy.sh").rstrip("/")
    payload = {
        "topic": topic,
        "title": title,
        "message": message,
        "priority": 4,
        "tags": ["ticket", "bell"],
        "click": click_url,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        server,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return 200 <= resp.status < 300


def notify_telegram(cfg: dict[str, Any], title: str, message: str, click_url: str) -> bool:
    token = str(cfg.get("telegram_bot_token") or "").strip()
    chat_id = str(cfg.get("telegram_chat_id") or "").strip()
    if not token or not chat_id:
        return False
    text = f"{title}\n\n{message}\n\n{click_url}"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return 200 <= resp.status < 300


def send_notifications(cfg: dict[str, Any], title: str, message: str, click_url: str) -> int:
    sent = 0
    if cfg.get("ntfy_topic"):
        try:
            if notify_ntfy(cfg, title, message, click_url):
                print("[NOTIFY] ntfy 전송 완료")
                sent += 1
        except Exception as e:
            print(f"[ERROR] ntfy 전송 실패: {e}", file=sys.stderr)

    if cfg.get("telegram_bot_token") and cfg.get("telegram_chat_id"):
        try:
            if notify_telegram(cfg, title, message, click_url):
                print("[NOTIFY] Telegram 전송 완료")
                sent += 1
        except Exception as e:
            print(f"[ERROR] Telegram 전송 실패: {e}", file=sys.stderr)

    if sent == 0 and not cfg.get("ntfy_topic") and not cfg.get("telegram_bot_token"):
        print("[WARN] 알림 채널(ntfy_topic 또는 telegram_bot_token)이 설정되지 않았습니다.")

    return sent


def format_alert_message(slots: list[dict[str, Any]]) -> tuple[str, str]:
    by_date: dict[str, list[dict[str, Any]]] = {}
    for s in slots:
        by_date.setdefault(s["date"], []).append(s)

    lines: list[str] = []
    for d in sorted(by_date.keys()):
        items = ", ".join(f"{s['time']}({s['remaining']}석)" for s in by_date[d][:8])
        extra = f" 외 {len(by_date[d]) - 8}개" if len(by_date[d]) > 8 else ""
        lines.append(f"- {d}: {items}{extra}")

    first_url = slots[0]["url"]
    return "\n".join(lines), first_url


def main() -> int:
    parser = argparse.ArgumentParser(description="네이버 예약 가능 여부 감시 스크립트")
    parser.add_argument("--dry-run", action="store_true", help="알림을 보내지 않고 결과만 출력")
    parser.add_argument("--test-notify", action="store_true", help="테스트 알림 발송")
    parser.add_argument("--verbose", action="store_true", help="모든 날짜 상태 출력")
    args = parser.parse_args()

    cfg = load_config()
    now_str = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")

    if args.test_notify:
        test_url = build_booking_url(cfg, (datetime.now(KST) + timedelta(days=1)).date().isoformat())
        sent = send_notifications(
            cfg,
            f"[테스트] {cfg['item_name']} 예약 알림",
            f"정상적으로 연동되었습니다! ({now_str})\n예약 가능 상태가 되면 이 채널로 알림을 보내드립니다.",
            test_url,
        )
        return 0 if sent > 0 else 1

    start_d, end_d = resolve_date_range(cfg, datetime.now(KST))
    print(f"[{now_str}] '{cfg['item_name']}' 예약 현황 확인 중 ({start_d.isoformat()} ~ {end_d.isoformat()})")
    try:
        daily_summary, available_slots = check_availability(cfg)
    except urllib.error.HTTPError as e:
        print(f"[ERROR] 네이버 API HTTP 오류: {e.code} {e.reason}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"[ERROR] 확인 중 예외 발생: {e}", file=sys.stderr)
        return 1

    open_dates = [d for d, v in sorted(daily_summary.items()) if v["status"] == "예약가능"]
    soldout_dates = [d for d, v in sorted(daily_summary.items()) if v["status"] == "매진"]
    closed_dates = [d for d, v in sorted(daily_summary.items()) if v["status"] not in ("예약가능", "매진")]

    print(f"요약: 예약가능 {len(open_dates)}일 / 매진 {len(soldout_dates)}일 / 미오픈·휴무 {len(closed_dates)}일")

    if args.verbose:
        for d, v in sorted(daily_summary.items()):
            print(f"  {d}: {v['status']} (잔여 {v['remaining']}/{v['stock']})")

    prev_slots = load_state()
    current_map = {f"{s['date']} {s['time']}": s["remaining"] for s in available_slots}

    has_new_or_increased = any(
        (key not in prev_slots) or (rem > prev_slots[key])
        for key, rem in current_map.items()
    )

    if available_slots:
        body, first_url = format_alert_message(available_slots)
        print("예약 가능 슬롯 발견:\n" + body)
        if not args.dry_run and (has_new_or_increased or cfg.get("alert_on_every_run")):
            title = f"[예약가능] {cfg['item_name']} ({len(open_dates)}일)"
            send_notifications(cfg, title, body, first_url)
        elif not has_new_or_increased and not args.dry_run:
            print("[SKIP] 이전 알림과 동일한 슬롯이므로 중복 알림을 생략합니다.")
    else:
        print("현재 예약 가능한 날짜가 없습니다.")

    if not args.dry_run and current_map != prev_slots:
        save_state(available_slots)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
