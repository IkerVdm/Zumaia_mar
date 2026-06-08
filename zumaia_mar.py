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
from zoneinfo import ZoneInfo


USER_AGENT = "Mozilla/5.0 (compatible; ZumaiaMar/3.0; +https://openai.com)"
TIMEZONE = "Europe/Madrid"
LOCAL_TZ = ZoneInfo(TIMEZONE)
LATITUDE = 43.296
LONGITUDE = -2.257

OPEN_METEO_WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
MET_SUN_URL = "https://api.met.no/weatherapi/sunrise/3.0/sun"
MET_MOON_URL = "https://api.met.no/weatherapi/sunrise/3.0/moon"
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
class AstronomyDay:
    day: date
    sunrise: datetime | None
    sunset: datetime | None
    daylight_hours: float | None
    moonrise: datetime | None
    moonset: datetime | None
    moon_phase_value: float | None
    moon_phase_name: str | None
    moon_fishing_note: str | None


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
    sunrise: datetime | None
    sunset: datetime | None
    moonrise: datetime | None
    moonset: datetime | None
    moon_phase_name: str | None
    moon_phase_value: float | None
    moon_fishing_note: str | None
    previous_tide_change: str | None
    next_tide_change: str | None
    activity_note: str | None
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


def parse_local_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None
    return datetime.fromisoformat(raw).astimezone(LOCAL_TZ).replace(tzinfo=None)


def local_offset_for_day(day: date) -> str:
    noon = datetime.combine(day, time(12, 0), tzinfo=LOCAL_TZ)
    offset = noon.utcoffset() or timedelta()
    minutes = int(offset.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    minutes = abs(minutes)
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def moon_phase_name(value: float | None) -> str | None:
    if value is None:
        return None
    if value == 0 or value == 360:
        return "Luna nueva"
    if value < 90:
        return "Creciente"
    if value == 180:
        return "Luna llena"
    if value < 180:
        return "Gibosa creciente"
    if value < 270:
        return "Gibosa menguante"
    return "Menguante"


def moon_fishing_note(value: float | None) -> str | None:
    if value is None:
        return None
    if value <= 25 or value >= 335:
        return "Luna nueva: mareas más vivas, noches oscuras y actividad más apoyada en corriente y cambios de luz."
    if 155 <= value <= 205:
        return "Luna llena: mareas más vivas; puede haber más movimiento nocturno y alrededor de salida y puesta de luna."
    if 70 <= value <= 110 or 250 <= value <= 290:
        return "Cuarto lunar: mareas algo más suaves y ventanas de actividad más discretas."
    return "Fase intermedia: suele ayudar si coincide con amanecer, atardecer o cambio de marea."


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


def nearest_tide_changes(target: datetime, turns: list[TideTurn]) -> tuple[TideTurn | None, TideTurn | None]:
    previous_turn = None
    next_turn = None
    for turn in turns:
        if turn.when <= target:
            previous_turn = turn
        elif next_turn is None:
            next_turn = turn
            break
    return previous_turn, next_turn


def fetch_open_meteo_points(days: int = 7) -> dict[datetime, ForecastPoint]:
    weather = fetch_json(
        OPEN_METEO_WEATHER_URL,
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "hourly": ["wind_speed_10m", "wind_gusts_10m"],
            "wind_speed_unit": "kn",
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

    current = datetime.now(LOCAL_TZ).date()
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


def fetch_astronomy_days(start_day: date, days: int) -> dict[date, AstronomyDay]:
    solar = fetch_json(
        OPEN_METEO_WEATHER_URL,
        {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "daily": ["sunrise", "sunset", "daylight_duration"],
            "timezone": TIMEZONE,
            "forecast_days": days,
        },
    )

    result: dict[date, AstronomyDay] = {}
    for index, raw_day in enumerate(solar["daily"]["time"]):
        day = date.fromisoformat(raw_day)
        result[day] = AstronomyDay(
            day=day,
            sunrise=parse_local_datetime(solar["daily"]["sunrise"][index]),
            sunset=parse_local_datetime(solar["daily"]["sunset"][index]),
            daylight_hours=solar["daily"]["daylight_duration"][index] / 3600.0,
            moonrise=None,
            moonset=None,
            moon_phase_value=None,
            moon_phase_name=None,
            moon_fishing_note=None,
        )

    for offset in range(days):
        day = start_day + timedelta(days=offset)
        data = result.setdefault(
            day,
            AstronomyDay(
                day=day,
                sunrise=None,
                sunset=None,
                daylight_hours=None,
                moonrise=None,
                moonset=None,
                moon_phase_value=None,
                moon_phase_name=None,
                moon_fishing_note=None,
            ),
        )
        moon = fetch_json(
            MET_MOON_URL,
            {
                "lat": LATITUDE,
                "lon": LONGITUDE,
                "date": day.isoformat(),
                "offset": local_offset_for_day(day),
            },
        )
        props = moon.get("properties", {})
        data.moonrise = parse_local_datetime(props.get("moonrise", {}).get("time"))
        data.moonset = parse_local_datetime(props.get("moonset", {}).get("time"))
        moonphase = props.get("moonphase")
        if isinstance(moonphase, dict):
            data.moon_phase_value = moonphase.get("value")
        else:
            data.moon_phase_value = moonphase
        data.moon_phase_name = moon_phase_name(data.moon_phase_value)
        data.moon_fishing_note = moon_fishing_note(data.moon_phase_value)

    return result


def nearest_forecast_point(points: dict[datetime, ForecastPoint], target: datetime) -> ForecastPoint | None:
    if target in points:
        return points[target]
    if not points:
        return None
    return min(points.values(), key=lambda point: abs((point.when - target).total_seconds()))


def classify_window(
    *,
    reference: datetime,
    wave_m: float | None,
    wind_kn: float | None,
    gust_kn: float | None,
    tide_height_m: float | None,
    astronomy: AstronomyDay | None,
    previous_turn: TideTurn | None,
    next_turn: TideTurn | None,
    max_wave_m: float,
    max_wind_kn: float,
    max_gust_kn: float,
    min_exit_tide_m: float,
) -> tuple[str, list[str], float, str | None]:
    reasons: list[str] = []
    status = "VERDE"
    score = 100.0
    activity_notes: list[str] = []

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

    for label, solar_event in (("amanecer", astronomy.sunrise if astronomy else None), ("atardecer", astronomy.sunset if astronomy else None)):
        if solar_event is None:
            continue
        delta_minutes = abs((reference - solar_event).total_seconds()) / 60.0
        if delta_minutes <= 90:
            score += 8
            activity_notes.append(f"cerca del {label}")
            reasons.append(f"ventana próxima al {label}")
            break

    closest_tide_delta = None
    closest_tide_turn = None
    for turn in (previous_turn, next_turn):
        if turn is None:
            continue
        delta_minutes = abs((reference - turn.when).total_seconds()) / 60.0
        if closest_tide_delta is None or delta_minutes < closest_tide_delta:
            closest_tide_delta = delta_minutes
            closest_tide_turn = turn
    if closest_tide_turn is not None and closest_tide_delta is not None:
        if closest_tide_delta <= 90:
            score += 10
            activity_notes.append(f"muy cerca de {closest_tide_turn.kind} ({closest_tide_turn.when.strftime('%H:%M')})")
            reasons.append(f"cambio de marea cercano: {closest_tide_turn.kind} {closest_tide_turn.when.strftime('%H:%M')}")
        elif closest_tide_delta <= 180:
            score += 4
            activity_notes.append(f"dentro de la franja activa de {closest_tide_turn.kind}")

    if astronomy and astronomy.moon_phase_name:
        if astronomy.moon_phase_value is not None and (
            astronomy.moon_phase_value <= 25
            or astronomy.moon_phase_value >= 335
            or 155 <= astronomy.moon_phase_value <= 205
        ):
            score += 4
            reasons.append(f"fase lunar marcada: {astronomy.moon_phase_name.lower()}")

    if status == "AMARILLO":
        score -= 20
    elif status == "ROJO":
        score -= 100

    if not reasons:
        reasons.append("condiciones contenidas y sin señales claras de problema")

    activity_note = ", ".join(activity_notes) if activity_notes else None
    return status, reasons, round(score, 1), activity_note


def tide_change_label(turn: TideTurn | None) -> str | None:
    if turn is None:
        return None
    return f"{turn.kind.capitalize()} {turn.when.strftime('%H:%M')} ({turn.height_m:.2f} m)"


def build_daily_window(
    reference: datetime,
    points: dict[datetime, ForecastPoint],
    tide_week: dict[date, list[TideTurn]],
    astronomy_days: dict[date, AstronomyDay],
    args: argparse.Namespace,
) -> DayWindow:
    forecast = nearest_forecast_point(points, reference)
    nearby_turns = tide_turns_around(reference, tide_week)
    tide_height = interpolate_tide_height(reference, nearby_turns)
    previous_turn, next_turn = nearest_tide_changes(reference, nearby_turns)
    astronomy = astronomy_days.get(reference.date())
    start = reference - timedelta(minutes=90)
    end = reference + timedelta(minutes=60)
    status, reasons, score, activity_note = classify_window(
        reference=reference,
        wave_m=forecast.wave_m if forecast else None,
        wind_kn=forecast.wind_kn if forecast else None,
        gust_kn=forecast.gust_kn if forecast else None,
        tide_height_m=tide_height,
        astronomy=astronomy,
        previous_turn=previous_turn,
        next_turn=next_turn,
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
        sunrise=astronomy.sunrise if astronomy else None,
        sunset=astronomy.sunset if astronomy else None,
        moonrise=astronomy.moonrise if astronomy else None,
        moonset=astronomy.moonset if astronomy else None,
        moon_phase_name=astronomy.moon_phase_name if astronomy else None,
        moon_phase_value=astronomy.moon_phase_value if astronomy else None,
        moon_fishing_note=astronomy.moon_fishing_note if astronomy else None,
        previous_tide_change=tide_change_label(previous_turn),
        next_tide_change=tide_change_label(next_turn),
        activity_note=activity_note,
        status=status,
        score=score,
        reasons=reasons,
    )


def find_best_windows(
    points: dict[datetime, ForecastPoint],
    tide_week: dict[date, list[TideTurn]],
    astronomy_days: dict[date, AstronomyDay],
    args: argparse.Namespace,
    days: int,
) -> list[DayWindow]:
    start_day = datetime.now(LOCAL_TZ).date()
    windows: list[DayWindow] = []
    for offset in range(days):
        day = start_day + timedelta(days=offset)
        day_turns = tide_week.get(day, [])
        for turn in day_turns:
            if not time(5, 0) <= turn.when.time() <= time(21, 30):
                continue
            windows.append(build_daily_window(turn.when, points, tide_week, astronomy_days, args))

        astronomy = astronomy_days.get(day)
        for solar_event in (astronomy.sunrise if astronomy else None, astronomy.sunset if astronomy else None):
            if solar_event is not None:
                windows.append(build_daily_window(solar_event, points, tide_week, astronomy_days, args))

        for probe_hour in (7, 9, 11, 13, 15, 17):
            probe = datetime.combine(day, time(probe_hour, 0))
            windows.append(build_daily_window(probe, points, tide_week, astronomy_days, args))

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
        (
            f"Sol: sale {window.sunrise.strftime('%H:%M') if window.sunrise else '-'}, "
            f"se pone {window.sunset.strftime('%H:%M') if window.sunset else '-'}."
        ),
        (
            f"Luna: {window.moon_phase_name or '-'}, sale {window.moonrise.strftime('%H:%M') if window.moonrise else '-'}, "
            f"se pone {window.moonset.strftime('%H:%M') if window.moonset else '-'}."
        ),
        f"Cambios de marea: anterior {window.previous_tide_change or '-'}; siguiente {window.next_tide_change or '-'}.",
        f"Avisos oficiales cercanos: {alert_text}",
    ]
    if window.activity_note:
        lines.append(f"Actividad potencial: {window.activity_note}.")
    if window.moon_fishing_note:
        lines.append(f"Lectura lunar: {window.moon_fishing_note}")
    lines.append("Motivos: " + "; ".join(window.reasons[:4]) + ".")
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
        extra = []
        if window.activity_note:
            extra.append(window.activity_note)
        if window.moon_phase_name:
            extra.append(window.moon_phase_name.lower())
        lines.append(
            f"{index}. {weekday} {window.reference.strftime('%d-%m')} "
            f"{window.start.strftime('%H:%M')}-{window.end.strftime('%H:%M')} "
            f"[{window.status}] "
            f"ola {format_value(window.wave_m, ' m', 2)}, "
            f"viento {format_value(window.wind_kn, ' kn')}, "
            f"rachas {format_value(window.gust_kn, ' kn')}, "
            f"marea {format_value(window.tide_height_m, ' m', 2)}, "
            f"sol {window.sunrise.strftime('%H:%M') if window.sunrise else '-'}/{window.sunset.strftime('%H:%M') if window.sunset else '-'}, "
            f"luna {window.moon_phase_name or '-'}."
        )
        if extra:
            lines.append(f"   Clave: {', '.join(extra)}.")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Parte de mar para Zumaia, listo para automatizar con OpenClaw.")
    parser.add_argument("--mode", choices=("day", "week"), default="day")
    parser.add_argument("--when", help="Fecha/hora local objetivo, formato YYYY-MM-DDTHH:MM")
    parser.add_argument("--days", type=int, default=7, help="Días a resumir en modo week")
    parser.add_argument("--max-wave-m", type=float, default=1.8)
    parser.add_argument("--max-wind-kn", type=float, default=15.0)
    parser.add_argument("--max-gust-kn", type=float, default=22.0)
    parser.add_argument("--min-exit-tide-m", type=float, default=2.0)
    parser.add_argument("--json", action="store_true", help="Saca también JSON")
    parser.add_argument("--openclaw", action="store_true", help="Texto corto optimizado para OpenClaw")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    generated_at = datetime.now(LOCAL_TZ).replace(tzinfo=None, second=0, microsecond=0)
    target = datetime.fromisoformat(args.when) if args.when else generated_at

    start_day = generated_at.date()
    points = fetch_open_meteo_points(days=max(args.days, 7))
    tide_week = fetch_tide_week()
    astronomy_days = fetch_astronomy_days(start_day, max(args.days, 7))
    alert_text = fetch_aemet_alert_text()

    if args.mode == "day":
        window = build_daily_window(target, points, tide_week, astronomy_days, args)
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
            print(f"Sol: {window.sunrise.strftime('%H:%M') if window.sunrise else '-'} / {window.sunset.strftime('%H:%M') if window.sunset else '-'}")
            print(
                f"Luna: {window.moon_phase_name or '-'} | "
                f"{window.moonrise.strftime('%H:%M') if window.moonrise else '-'} / "
                f"{window.moonset.strftime('%H:%M') if window.moonset else '-'}"
            )
            print(f"Cambio de marea anterior: {window.previous_tide_change or '-'}")
            print(f"Cambio de marea siguiente: {window.next_tide_change or '-'}")
            if window.activity_note:
                print(f"Actividad potencial: {window.activity_note}")
            if window.moon_fishing_note:
                print(f"Lectura lunar: {window.moon_fishing_note}")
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
        windows = find_best_windows(points, tide_week, astronomy_days, args, args.days)
        if args.openclaw:
            print(render_openclaw_weekly(windows, alert_text, args.days))
        else:
            print(f"Zumaia - resumen semanal {args.days} días")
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
                print(
                    f"   sol {window.sunrise.strftime('%H:%M') if window.sunrise else '-'} / "
                    f"{window.sunset.strftime('%H:%M') if window.sunset else '-'}, "
                    f"luna {window.moon_phase_name or '-'}"
                )
                print(
                    f"   marea anterior {window.previous_tide_change or '-'} | "
                    f"siguiente {window.next_tide_change or '-'}"
                )
                if window.activity_note:
                    print(f"   actividad {window.activity_note}")
                if window.moon_fishing_note:
                    print(f"   lunar {window.moon_fishing_note}")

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
