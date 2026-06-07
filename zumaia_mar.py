from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from html import unescape
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


USER_AGENT = "Mozilla/5.0 (compatible; ZumaiaMar/2.0; +https://openai.com)"
TIMEZONE = "Europe/Madrid"
LATITUDE = 43.296
LONGITUDE = -2.257

OPEN_METEO_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
AEMET_GIPUZKOA_URL = (
    "https://www.aemet.es/es/eltiempo/prediccion/maritima"
    "?area=can1&opc1=0&opc2=martot&opc3=1"
)
TIDECHECKER_URL = "https://tidechecker.com/spain/euskadi/zumaia/"

SPANISH_WEEKDAYS = [
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
]


@dataclass
class ForecastPoint:
    when: datetime
    wind_kn: float | None
    gust_kn: float | None
    wave_m: float | None
    period_s: float | None


@dataclass
class TideTurn:
    kind: str
    when: datetime
    height_m: float


@dataclass
class DayWindow:
    start: datetime
    end: datetime
    reference: datetime
    tide_height_m: float | None
    wind_kn: float | None
    gust_kn: float | None
    wave_m: float | None
    period_s: float | None
    status: str
    score: float
    reasons: list[str]


def fetch_text(url: str) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8", "ignore")


def fetch_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    full_url = f"{url}?{urlencode(params, doseq=True)}"
    return json.loads(fetch_text(full_url))


def format_value(value: float | None, suffix: str, digits: int = 1) -> str:
    if value is None:
        return "-"
    return f"{value:.{digits}f}{suffix}"


def interpolate_tide_height(target: datetime, turns: list[TideTurn]) -> float | None:
    if len(turns) < 2:
        return None

    ordered = sorted(turns, key=lambda turn: turn.when)
    for start, end in zip(ordered, ordered[1:]):
        if start.when <= target <= end.when:
            span = (end.when - start.when).total_seconds()
            if span <= 0:
                return start.height_m
            ratio = (target - start.when).total_seconds() / span
            return start.height_m + (end.height_m - start.height_m) * ratio
    return None


def tide_turns_around(target: datetime, tide_week: dict[date, list[TideTurn]]) -> list[TideTurn]:
    combined: list[TideTurn] = []
    for day_offset in (-1, 0, 1):
        combined.extend(tide_week.get(target.date() + timedelta(days=day_offset), []))
    return sorted(combined, key=lambda turn: turn.when)


def fetch_open_meteo_points(days: int = 7) -> dict[datetime, ForecastPoint]:
    weather = fetch_json(
        OPEN_METEO_WEATHER_URL,
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "hourly": ["wind_speed_10m", "wind_gusts_10m"],
            "windspeed_unit": "kn",
            "timezone": TIMEZONE,
            "forecast_days": days,
        },
    )
    marine = fetch_json(
        OPEN_METEO_MARINE_URL,
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "hourly": ["wave_height", "wave_period"],
            "timezone": TIMEZONE,
            "forecast_days": days,
        },
    )

    points: dict[datetime, ForecastPoint] = {}
    marine_by_time = {
        datetime.fromisoformat(raw): index for index, raw in enumerate(marine["hourly"]["time"])
    }
    for index, raw in enumerate(weather["hourly"]["time"]):
        when = datetime.fromisoformat(raw)
        marine_index = marine_by_time.get(when)
        points[when] = ForecastPoint(
            when=when,
            wind_kn=weather["hourly"]["wind_speed_10m"][index],
            gust_kn=weather["hourly"]["wind_gusts_10m"][index],
            wave_m=marine["hourly"]["wave_height"][marine_index] if marine_index is not None else None,
            period_s=marine["hourly"]["wave_period"][marine_index] if marine_index is not None else None,
        )
    return points


def fetch_tide_week() -> dict[date, list[TideTurn]]:
    html = fetch_text(TIDECHECKER_URL)
    blocks = re.findall(
        r"(Sun, \d+th|Mon, \d+th|Tue, \d+th|Wed, \d+th|Thu, \d+th|Fri, \d+th|Sat, \d+th)(.*?)(?=(?:Sun, \d+th|Mon, \d+th|Tue, \d+th|Wed, \d+th|Thu, \d+th|Fri, \d+th|Sat, \d+th)|The panel near the top)",
        html,
        re.DOTALL,
    )
    if not blocks:
        raise RuntimeError("No se pudo leer la tabla semanal de mareas")

    current = datetime.now().date()
    month = current.month
    year = current.year
    result: dict[date, list[TideTurn]] = {}

    month_rollover_seen = False
    previous_day_num = 0
    for header, body in blocks:
        day_num_match = re.search(r"(\d+)th", header)
        if not day_num_match:
            continue
        day_num = int(day_num_match.group(1))
        if previous_day_num and day_num < previous_day_num and not month_rollover_seen:
            month += 1
            if month == 13:
                month = 1
                year += 1
            month_rollover_seen = True
        previous_day_num = day_num

        day_date = date(year, month, day_num)
        turns: list[TideTurn] = []
        for kind, hhmm, height in re.findall(
            r">\s*(Low|High)\s*</span>.*?>\s*([0-9]{2}:[0-9]{2})\s*</span>.*?data-m=\"([0-9.]+)\"",
            body,
            re.DOTALL,
        ):
            turns.append(
                TideTurn(
                    kind="pleamar" if kind == "High" else "bajamar",
                    when=datetime.combine(day_date, datetime.strptime(hhmm, "%H:%M").time()),
                    height_m=float(height),
                )
            )
        result[day_date] = turns
    return result


def fetch_aemet_alert_text() -> str:
    html = fetch_text(AEMET_GIPUZKOA_URL)
    alert_match = re.search(
        r'<div class="contenedor_central[^>]*>\s*<h3.*?>Avisos.*?</h3>.*?<div class="texto_normal">\s*(.*?)</div>',
        html,
        re.DOTALL,
    )
    if not alert_match:
        return "Avisos no disponibles"
    return unescape(re.sub(r"<.*?>", " ", alert_match.group(1))).strip()


def nearest_forecast_point(points: dict[datetime, ForecastPoint], target: datetime) -> ForecastPoint | None:
    if target in points:
        return points[target]
    if not points:
        return None
    return min(points.values(), key=lambda point: abs((point.when - target).total_seconds()))


def classify_window(
    *,
    wave_m: float | None,
    wind_kn: float | None,
    gust_kn: float | None,
    tide_height_m: float | None,
    max_wave_m: float,
    max_wind_kn: float,
    max_gust_kn: float,
    min_exit_tide_m: float,
) -> tuple[str, list[str], float]:
    reasons: list[str] = []
    status = "VERDE"
    score = 100.0

    if wave_m is not None:
        score -= wave_m * 18
        if wave_m > max_wave_m:
            status = "ROJO"
            reasons.append(f"ola {wave_m:.2f} m por encima del umbral {max_wave_m:.2f} m")
        elif wave_m > max_wave_m * 0.8 and status != "ROJO":
            status = "AMARILLO"
            reasons.append(f"ola ya cerca del límite: {wave_m:.2f} m")

    if gust_kn is not None:
        score -= gust_kn * 1.5
        if gust_kn > max_gust_kn:
            status = "ROJO"
            reasons.append(f"rachas {gust_kn:.1f} kn por encima del umbral {max_gust_kn:.1f} kn")
        elif gust_kn > max_gust_kn * 0.8 and status != "ROJO":
            status = "AMARILLO"
            reasons.append(f"rachas relativamente altas: {gust_kn:.1f} kn")

    if wind_kn is not None:
        score -= wind_kn
        if wind_kn > max_wind_kn and status == "VERDE":
            status = "AMARILLO"
            reasons.append(f"viento sostenido {wind_kn:.1f} kn")

    if tide_height_m is not None:
        score += tide_height_m * 6
        if tide_height_m < min_exit_tide_m:
            if status != "ROJO":
                status = "AMARILLO"
            reasons.append(f"marea de salida justa: {tide_height_m:.2f} m")
        else:
            reasons.append(f"marea suficiente para la salida: {tide_height_m:.2f} m")

    if not reasons:
        reasons.append("condiciones contenidas y sin señales claras de problema")

    return status, reasons, round(score, 1)


def build_daily_window(
    reference: datetime,
    points: dict[datetime, ForecastPoint],
    tide_week: dict[date, list[TideTurn]],
    args: argparse.Namespace,
) -> DayWindow:
    forecast = nearest_forecast_point(points, reference)
    tide_height = interpolate_tide_height(reference, tide_turns_around(reference, tide_week))
    start = reference - timedelta(minutes=90)
    end = reference + timedelta(minutes=60)
    status, reasons, score = classify_window(
        wave_m=forecast.wave_m if forecast else None,
        wind_kn=forecast.wind_kn if forecast else None,
        gust_kn=forecast.gust_kn if forecast else None,
        tide_height_m=tide_height,
        max_wave_m=args.max_wave_m,
        max_wind_kn=args.max_wind_kn,
        max_gust_kn=args.max_gust_kn,
        min_exit_tide_m=args.min_exit_tide_m,
    )
    return DayWindow(
        start=start,
        end=end,
        reference=reference,
        tide_height_m=tide_height,
        wind_kn=forecast.wind_kn if forecast else None,
        gust_kn=forecast.gust_kn if forecast else None,
        wave_m=forecast.wave_m if forecast else None,
        period_s=forecast.period_s if forecast else None,
        status=status,
        score=score,
        reasons=reasons,
    )


def find_best_windows(
    points: dict[datetime, ForecastPoint],
    tide_week: dict[date, list[TideTurn]],
    args: argparse.Namespace,
    days: int,
) -> list[DayWindow]:
    start_day = datetime.now().date()
    windows: list[DayWindow] = []
    for offset in range(days):
        day = start_day + timedelta(days=offset)
        day_turns = tide_week.get(day, [])
        for turn in day_turns:
            if turn.kind != "pleamar":
                continue
            if not time(5, 0) <= turn.when.time() <= time(21, 30):
                continue
            windows.append(build_daily_window(turn.when, points, tide_week, args))

        for probe_hour in (7, 9, 11, 13, 15, 17):
            probe = datetime.combine(day, time(probe_hour, 0))
            windows.append(build_daily_window(probe, points, tide_week, args))

    dedup: dict[tuple[date, int], DayWindow] = {}
    for window in windows:
        key = (window.reference.date(), window.reference.hour)
        current = dedup.get(key)
        if current is None or window.score > current.score:
            dedup[key] = window

    ordered = sorted(dedup.values(), key=lambda item: item.score, reverse=True)
    filtered: list[DayWindow] = []
    for window in ordered:
        clash = False
        for existing in filtered:
            if (
                existing.reference.date() == window.reference.date()
                and abs((existing.reference - window.reference).total_seconds()) < 3 * 3600
            ):
                clash = True
                break
        if not clash:
            filtered.append(window)
    return filtered


def render_openclaw_day(window: DayWindow, alert_text: str) -> str:
    weekday = SPANISH_WEEKDAYS[window.reference.weekday()]
    lines = [
        f"Parte para Zumaia, {weekday} {window.reference.strftime('%d-%m-%Y')}.",
        f"Ventana sugerida: {window.start.strftime('%H:%M')}-{window.end.strftime('%H:%M')}.",
        (
            f"Estado: {window.status}. Viento {format_value(window.wind_kn, ' kn')}, "
            f"rachas {format_value(window.gust_kn, ' kn')}, ola {format_value(window.wave_m, ' m', 2)}, "
            f"periodo {format_value(window.period_s, ' s', 1)}, marea {format_value(window.tide_height_m, ' m', 2)}."
        ),
        f"Avisos oficiales cercanos: {alert_text}",
        "Motivos: " + "; ".join(window.reasons[:3]) + ".",
    ]
    return "\n".join(lines)


def render_openclaw_weekly(windows: list[DayWindow], alert_text: str, days: int) -> str:
    lines = [
        f"Resumen de pesca para Zumaia, próximos {days} días.",
        f"Avisos oficiales cercanos: {alert_text}",
        "",
        "Mejores opciones:",
    ]
    for index, window in enumerate(windows[: min(7, len(windows))], start=1):
        weekday = SPANISH_WEEKDAYS[window.reference.weekday()]
        lines.append(
            f"{index}. {weekday} {window.reference.strftime('%d-%m')} "
            f"{window.start.strftime('%H:%M')}-{window.end.strftime('%H:%M')} "
            f"[{window.status}] "
            f"ola {format_value(window.wave_m, ' m', 2)}, "
            f"viento {format_value(window.wind_kn, ' kn')}, "
            f"rachas {format_value(window.gust_kn, ' kn')}, "
            f"marea {format_value(window.tide_height_m, ' m', 2)}."
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Parte de mar para Zumaia, listo para automatizar con OpenClaw.")
    parser.add_argument("--mode", choices=("day", "week"), default="day")
    parser.add_argument("--when", help="Fecha/hora local objetivo, formato YYYY-MM-DDTHH:MM")
    parser.add_argument("--days", type=int, default=7, help="Dias a resumir en modo week")
    parser.add_argument("--max-wave-m", type=float, default=1.8)
    parser.add_argument("--max-wind-kn", type=float, default=15.0)
    parser.add_argument("--max-gust-kn", type=float, default=22.0)
    parser.add_argument("--min-exit-tide-m", type=float, default=2.0)
    parser.add_argument("--json", action="store_true", help="Saca tambien JSON")
    parser.add_argument("--openclaw", action="store_true", help="Texto corto optimizado para OpenClaw")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    generated_at = datetime.now().replace(second=0, microsecond=0)
    target = datetime.fromisoformat(args.when) if args.when else generated_at

    points = fetch_open_meteo_points(days=max(args.days, 7))
    tide_week = fetch_tide_week()
    alert_text = fetch_aemet_alert_text()

    if args.mode == "day":
        window = build_daily_window(target, points, tide_week, args)
        if args.openclaw:
            print(render_openclaw_day(window, alert_text))
        else:
            print(f"Zumaia - consulta {target.strftime('%Y-%m-%d %H:%M')} {TIMEZONE}")
            print(f"Generado en: {generated_at.strftime('%Y-%m-%d %H:%M')} {TIMEZONE}")
            print()
            print(f"Estado: {window.status}")
            print(f"Ventana sugerida: {window.start.strftime('%H:%M')} - {window.end.strftime('%H:%M')}")
            print(f"Viento: {format_value(window.wind_kn, ' kn')}")
            print(f"Rachas: {format_value(window.gust_kn, ' kn')}")
            print(f"Ola: {format_value(window.wave_m, ' m', 2)}")
            print(f"Periodo: {format_value(window.period_s, ' s', 1)}")
            print(f"Marea estimada: {format_value(window.tide_height_m, ' m', 2)}")
            print(f"Avisos oficiales: {alert_text}")
            print("Motivos:")
            for reason in window.reasons:
                print(f"- {reason}")

        payload = {
            "generated_at": generated_at.isoformat(timespec="minutes"),
            "mode": "day",
            "target": target.isoformat(timespec="minutes"),
            "official_alerts": alert_text,
            "window": asdict(window),
        }
    else:
        windows = find_best_windows(points, tide_week, args, args.days)
        if args.openclaw:
            print(render_openclaw_weekly(windows, alert_text, args.days))
        else:
            print(f"Zumaia - resumen semanal {args.days} dias")
            print(f"Generado en: {generated_at.strftime('%Y-%m-%d %H:%M')} {TIMEZONE}")
            print(f"Avisos oficiales cercanos: {alert_text}")
            print()
            for index, window in enumerate(windows[: min(10, len(windows))], start=1):
                weekday = SPANISH_WEEKDAYS[window.reference.weekday()]
                print(
                    f"{index}. {weekday} {window.reference.strftime('%d-%m-%Y')} "
                    f"{window.start.strftime('%H:%M')}-{window.end.strftime('%H:%M')} "
                    f"[{window.status}] score {window.score:.1f}"
                )
                print(
                    f"   ola {format_value(window.wave_m, ' m', 2)}, "
                    f"viento {format_value(window.wind_kn, ' kn')}, "
                    f"rachas {format_value(window.gust_kn, ' kn')}, "
                    f"periodo {format_value(window.period_s, ' s', 1)}, "
                    f"marea {format_value(window.tide_height_m, ' m', 2)}"
                )
                print(f"   {', '.join(window.reasons[:3])}")

        payload = {
            "generated_at": generated_at.isoformat(timespec="minutes"),
            "mode": "week",
            "days": args.days,
            "official_alerts": alert_text,
            "windows": [asdict(window) for window in windows[: min(10, len(windows))]],
        }

    if args.json:
        print()
        print(json.dumps(payload, ensure_ascii=False, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
