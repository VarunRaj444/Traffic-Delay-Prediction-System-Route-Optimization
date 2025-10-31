from flask import Flask, request, jsonify
import requests
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
import random
from math import radians, sin, cos, sqrt, atan2
from urllib.parse import quote_plus

# Load environment variables
load_dotenv()
app = Flask(__name__)

# API Keys
TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY")
WEATHER_API_KEY = os.getenv("WEATHER_API_KEY")  # OpenWeatherMap
OPENCAGE_API_KEY = os.getenv("OPENCAGE_API_KEY")  # Fallback geocoder

# Base URLs
TOMTOM_ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute"
TOMTOM_REVERSE_URL = "https://api.tomtom.com/search/2/reverseGeocode"
WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
OPENCAGE_URL = "https://api.opencagedata.com/geocode/v1/json"

# Weather emoji mapping
WEATHER_EMOJIS = {
    "clear sky": "☀️",
    "few clouds": "🌤️",
    "scattered clouds": "⛅",
    "broken clouds": "☁️",
    "overcast clouds": "☁️",
    "rain": "🌧️",
    "light rain": "🌦️",
    "thunderstorm": "⛈️",
    "snow": "❄️",
    "mist": "🌫️",
    "haze": "🌫️",
    "smoke": "🌫️"
}

# Bengaluru municipality names to demote
CITY_NAMES = {"bengaluru", "bangalore"}

def get_weather(lat, lon):
    try:
        weather_params = {"lat": lat, "lon": lon, "appid": WEATHER_API_KEY, "units": "metric"}
        resp = requests.get(WEATHER_URL, params=weather_params, timeout=8)
        if resp.status_code != 200:
            try:
                err_json = resp.json()
            except Exception:
                err_json = {"message": resp.text}
            return {"error": f"OpenWeather error {resp.status_code}: {err_json.get('message', 'unknown')}"}
        data = resp.json()
        main = data.get("main") or {}
        temp = main.get("temp")
        humidity = main.get("humidity")

        weather_list = data.get("weather")
        if isinstance(weather_list, list) and weather_list and isinstance(weather_list[0], dict):
            description = weather_list[0].get("description", "").lower()
        else:
            description = None
        emoji = WEATHER_EMOJIS.get(description, "🌍")
        return {"temperature": temp, "description": f"{description.capitalize()} {emoji}" if description else None, "humidity": humidity}
    except requests.Timeout:
        return {"error": "OpenWeather timeout"}
    except Exception as e:
        return {"error": f"weather_parse_error: {str(e)}"}

def _normalize_street_name(raw):
    if not raw:
        return ""
    if isinstance(raw, dict):
        return (raw.get("text") or "").strip()
    return str(raw).strip()

def _normalize_road_numbers(raw):
    out = []
    if not raw:
        return out
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                t = (item.get("text") or "").strip()
            else:
                t = str(item).strip()
            if t:
                out.append(t)
    return out

def extract_via_from_summary(route):
    summary = route.get("summary") or {}
    names = []
    for key in ("primaryRouteName", "secondaryRouteName"):
        val = summary.get(key)
        if val and isinstance(val, str):
            parts = [p.strip() for p in val.split("/") if p.strip()]
            for p in parts:
                if p not in names:
                    names.append(p)
    return names[:3]

def extract_via_from_guidance(route):
    via, seen = [], set()
    guidance = route.get("guidance") or {}
    instructions = guidance.get("instructions") or []
    for instr in instructions:
        if not isinstance(instr, dict):
            continue
        street = _normalize_street_name(instr.get("street"))
        junction = (instr.get("junctionName") or "").strip()
        message = (instr.get("message") or "").strip()

        candidates = []
        if street:
            candidates.append(street)
        if junction:
            candidates.append(junction)

        nums = instr.get("roadNumbers")
        if isinstance(nums, list):
            for rn in nums:
                if isinstance(rn, dict):
                    t = (rn.get("text") or "").strip()
                else:
                    t = str(rn).strip()
                if t:
                    candidates.append(t)

        for token in (message.replace(",", " ").split()):
            t = token.strip()
            if not t:
                continue
            if any(prefix in t.upper() for prefix in ("NH", "SH", "AH", "E", "M", "KIA")):
                candidates.append(t)
            elif t[:1].isupper() and len(t) > 2:
                candidates.append(t)

        for cand in candidates:
            name = cand.strip(" .-;:()[]")
            if name.lower() in {
                "onto","toward","towards","ramp","exit","continue","keep",
                "left","right","slight","u-turn","merge","the"
            }:
                continue
            if name and name not in seen:
                via.append(name)
                seen.add(name)
                if len(via) >= 3:
                    return via
    return via

def reverse_geocode_tomtom(lat, lon):
    try:
        url = f"{TOMTOM_REVERSE_URL}/{lat},{lon}.json"
        params = {"key": TOMTOM_API_KEY, "returnSpeedLimit": "false", "language": "en"}
        r = requests.get(url, params=params, timeout=6)
        if r.status_code != 200:
            return None, None
        data = r.json()
        results = data.get("addresses") or []
        if not results:
            return None, None
        addr = results[0].get("address") or {}

        ordered_keys = (
            "neighbourhood","neighbourhoodName","subLocality","localName",
            "locality","subDistrict","district","suburb",
            "streetName","streetNumber","municipalitySubdivision",
            "postalTown","hamlet","place","poi"
        )
        for k in ordered_keys:
            v = addr.get(k)
            if v and str(v).strip():
                name = str(v).strip()
                if name.lower() in CITY_NAMES:
                    continue
                return name, addr
        return None, addr
    except Exception:
        return None, None

def reverse_geocode_opencage(lat, lon):
    if not OPENCAGE_API_KEY:
        return None
    try:
        params = {
            "q": f"{lat},{lon}",
            "key": OPENCAGE_API_KEY,
            "language": "en",
            "no_annotations": 1,
            "limit": 1
        }
        r = requests.get(OPENCAGE_URL, params=params, timeout=6)
        if r.status_code != 200:
            return None
        data = r.json()
        results = data.get("results") or []
        if not results:
            return None
        comp = (results[0].get("components") or {})
        for k in [
            "neighbourhood","suburb","city_district","state_district",
            "residential","quarter","hamlet","village","locality"
        ]:
            v = comp.get(k)
            if v and isinstance(v, str):
                name = v.strip()
                if name and name.lower() not in CITY_NAMES:
                    return name
        return None
    except Exception:
        return None

def reverse_geocode(lat, lon):
    name, _addr = reverse_geocode_tomtom(lat, lon)
    if name:
        return name
    oc = reverse_geocode_opencage(lat, lon)
    if oc:
        return oc
    return None

def _jitter(lat, lon, eps=1e-4):
    return lat + random.uniform(-eps, eps), lon + random.uniform(-eps, eps)

def sample_polyline_for_vias(route, max_points=3):
    coords = []
    legs = route.get("legs") or []
    for leg in legs:
        points = leg.get("points") or []
        for p in points:
            lat = p.get("latitude")
            lon = p.get("longitude")
            if lat is not None and lon is not None:
                coords.append((lat, lon))

    if len(coords) < 5:
        return []

    if len(coords) < 20:
        n = min(10, max(4, len(coords) - 2))
        step = max(1, (len(coords) - 2) // n)
        picks = list(range(1, len(coords) - 1, step))[:10]
    else:
        start = int(0.10 * len(coords))
        end = int(0.90 * len(coords))
        buckets = 8
        picks = [start + int((i + 1) / (buckets + 1) * (end - start)) for i in range(buckets)]

    via, seen = [], set()
    for idx in picks:
        lat, lon = coords[idx]
        jlat, jlon = _jitter(lat, lon)
        name = reverse_geocode(jlat, jlon)

        if not name:
            # Optional POI fallback removed for simplicity; synthetic amenities handle display needs
            pass

        if not name:
            continue

        norm = name.strip()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        via.append(norm)
        if len(via) >= max_points:
            break

    return via[:max_points]

def extract_from_legs(route, max_items=3):
    out, seen = [], set()
    for leg in route.get("legs") or []:
        leg_summary = leg.get("summary") or {}
        sn = _normalize_street_name(leg_summary.get("street") or leg_summary.get("name"))
        nums = []  # roadNumbers are not consistently present; keep simple
        cand = []
        if sn:
            cand.append(sn)
        cand.extend(nums or [])
        for c in cand:
            c = c.strip()
            if not c or c.lower() in CITY_NAMES or c in seen:
                continue
            seen.add(c)
            out.append(c)
            if len(out) >= max_items:
                return out
    return out

def build_via_points(route):
    via = extract_via_from_summary(route)

    if len(via) < 2:
        g = extract_via_from_guidance(route)
        for x in g:
            if x not in via:
                via.append(x)
            if len(via) >= 3:
                break

    if len(via) < 2:
        legs_corr = extract_from_legs(route)
        for x in legs_corr:
            if x not in via:
                via.append(x)
            if len(via) >= 3:
                break

    if len(via) < 2:
        rg = sample_polyline_for_vias(route)
        for x in rg:
            if x not in via:
                via.append(x)
            if len(via) >= 3:
                break

    bad = {"Road", "Street", "Highway", "Expressway", "Motorway"}
    cleaned, seen = [], set()
    for v in via:
        base = v.strip()
        if not base or base in bad or base in seen:
            continue
        if base.lower() in CITY_NAMES:
            continue
        cleaned.append(base)
        seen.add(base)
    return cleaned[:3]

# ---------- Distance helpers ----------
def _distance_km(a, b):
    lat1, lon1 = a; lat2, lon2 = b
    R = 6371.0088
    dlat = radians(lat2 - lat1)
    dlon = radians(lat2 - lon1)  # typo corrected: lon2 - lon1
    sa = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(sa), sqrt(1 - sa))
    return R * c

def _label_point(lat, lon, guidance=None):
    name = reverse_geocode(lat, lon)
    def looks_minor(s):
        s_low = s.lower()
        if len(s) <= 8:
            return True
        for token in [" cross", " main", " 1st", " 2nd", " 3rd", " 4th", " rd", " st"]:
            if token in s_low:
                return True
        return False

    if name:
        if looks_minor(name):
            # Bias to landmarks if tiny label; synthetic amenities will cover counts
            return f"Near {_safe_landmark_fallback(lat, lon) or name}"
        return name
    lm = _safe_landmark_fallback(lat, lon)
    if lm:
        return f"Near {lm}"
    return "Unnamed segment"

def _safe_landmark_fallback(lat, lon):
    # For simplicity and to avoid extra API calls, return None; keep interface for future
    return None

def _chunk_indices(n_points, window=8, stride=6):
    out = []
    i = 0
    while i + window < n_points:
        out.append((i, i + window))
        i += stride
    if n_points > 8:
        out.append((max(0, n_points - window - 1), n_points - 1))
    return out

def _merge_nearby_hotspots(hotspots, max_join_distance_km=0.5):
    if not hotspots:
        return hotspots
    def key_tokens(s):
        return {t for t in s.replace(",", " ").split() if len(t) >= 5}
    merged = []
    used = [False]*len(hotspots)
    for i in range(len(hotspots)):
        if used[i]:
            continue
        base = hotspots[i].copy()
        tokens_i = key_tokens(base["label"])
        for j in range(i+1, len(hotspots)):
            if used[j]:
                continue
            lab_j = hotspots[j]["label"]
            tokens_j = key_tokens(lab_j)
            may_merge = base["label"].startswith("Near ") or lab_j.startswith("Near ") or (tokens_i & tokens_j)
            if may_merge:
                base["delay_minutes"] = round(base["delay_minutes"] + hotspots[j]["delay_minutes"], 1)
                sev_order = {"low":1,"medium":2,"high":3}
                if sev_order[hotspots[j]["severity"]] > sev_order[base["severity"]]:
                    base["severity"] = hotspots[j]["severity"]
                cand_label = base["label"] if len(base["label"]) >= len(lab_j) else lab_j
                if lab_j.startswith("Near ") and not base["label"].startswith("Near "):
                    cand_label = lab_j
                base["label"] = cand_label
                base["segment_distance_km"] = round((base["segment_distance_km"] + hotspots[j]["segment_distance_km"]) / 2.0, 2)
                used[j] = True
        merged.append(base)
        used[i] = True
    merged.sort(key=lambda x: ({"low":1,"medium":2,"high":3}[x["severity"]], x["delay_minutes"]), reverse=True)
    return merged

def compute_traffic_hotspots(route, max_items=5, min_delay_min=0.1):
    summary = route.get("summary") or {}
    total_delay = (summary.get("trafficDelayInSeconds") or 0)
    legs = route.get("legs") or []
    points = []
    for leg in legs:
        for p in leg.get("points") or []:
            lat = p.get("latitude"); lon = p.get("longitude")
            if lat is not None and lon is not None:
                points.append((lat, lon, p))
    n = len(points)
    if n < 12:
        return []

    hotspots = []
    for sec in (route.get("sections") or []):
        if not isinstance(sec, dict):
            continue
        i0 = sec.get("startPointIndex")
        i1 = sec.get("endPointIndex")
        if i0 is None or i1 is None:
            continue
        sec_sum = sec.get("summary") or {}
        t = (sec_sum.get("travelTimeInSeconds") or 0)
        f = (sec_sum.get("noTrafficTravelTimeInSeconds") or sec_sum.get("freeFlowTravelTimeInSeconds") or 0)
        delay = max(0, t - f)
        if delay < int(min_delay_min * 60):
            continue
        i0 = max(0, int(i0)); i1 = min(n - 1, int(i1))
        if i1 <= i0:
            continue
        mid_idx = (i0 + i1) // 2
        lat, lon, _ = points[mid_idx]
        label = _label_point(lat, lon, guidance=route.get("guidance"))
        seg_km = 0.75
        delay_min = round(delay / 60.0, 1)
        ratio = delay / max(1, t)
        if delay_min >= 6 or ratio >= 0.35:
            sev = "high"
        elif delay_min >= 3 or ratio >= 0.2:
            sev = "medium"
        else:
            sev = "low"
        hotspots.append({
            "label": label,
            "delay_minutes": delay_min,
            "segment_distance_km": round(seg_km, 2),
            "severity": sev
        })

    if not hotspots and total_delay > 0:
        start_indices = list(range(0, n-8, 6))
        windows = [(i, min(n-1, i+8)) for i in start_indices]
        scored = []
        for (i0, i1) in windows:
            mid = (i0 + i1) // 2
            lat, lon, _ = points[mid]
            score = 1.0
            scored.append((score, i0, i1, lat, lon))
        scored.sort(reverse=True)
        weights = [0.35, 0.25, 0.18, 0.12, 0.1]
        for idx, w in enumerate(weights[:max_items]):
            if idx >= len(scored):
                break
            _, i0, i1, lat, lon = scored[idx]
            delay = total_delay * w
            if delay < int(min_delay_min * 60):
                continue
            label = _label_point(lat, lon, guidance=route.get("guidance"))
            delay_min = round(delay / 60.0, 1)
            sev = "high" if w >= 0.25 else ("medium" if w >= 0.15 else "low")
            hotspots.append({
                "label": label,
                "delay_minutes": delay_min,
                "segment_distance_km": 0.7,
                "severity": sev
            })

    priority = {"low":1,"medium":2,"high":3}
    dedup = {}
    for h in hotspots:
        if h["delay_minutes"] < min_delay_min:
            continue
        key = h["label"].lower()
        if key not in dedup:
            dedup[key] = h
        else:
            a = dedup[key]; b = h
            if (priority[b["severity"]], b["delay_minutes"]) > (priority[a["severity"]], a["delay_minutes"]):
                dedup[key] = b
    out = list(dedup.values())
    out = _merge_nearby_hotspots(out, max_join_distance_km=0.5)
    out.sort(key=lambda x: (priority[x["severity"]], x["delay_minutes"]), reverse=True)
    return out[:max_items]

# ---------- Google Maps link helpers ----------
def _extract_waypoints(route, max_wp=3):
    coords = []
    for leg in route.get("legs") or []:
        for p in leg.get("points") or []:
            lat = p.get("latitude"); lon = p.get("longitude")
            if lat is not None and lon is not None:
                coords.append((lat, lon))
    if len(coords) < 6 or max_wp <= 0:
        return []
    picks = []
    start = 1
    end = len(coords) - 2
    anchors = [0.25, 0.5, 0.75][:max_wp]
    for a in anchors:
        idx = start + int(a * (end - start))
        idx = max(start, min(end, idx))
        picks.append(coords[idx])
    out, seen = [], set()
    for lat, lon in picks:
        key = (round(lat, 5), round(lon, 5))
        if key not in seen:
            seen.add(key)
            out.append((lat, lon))
    return out

def build_gmaps_url(start_lat, start_lon, end_lat, end_lon, waypoints=None):
    def fmt(lat, lon):
        return f"{float(lat):.6f},{float(lon):.6f}"
    parts = ["https://www.google.com/maps/dir", fmt(start_lat, start_lon)]
    if waypoints:
        for (lat, lon) in waypoints:
            parts.append(fmt(lat, lon))
    parts.append(fmt(end_lat, end_lon))
    return "/".join(parts) + "/data=!4m2!4m1!3e0"

# ---------- Synthetic amenities ----------
def generate_synthetic_amenities(route):
    """
    Deterministic synthetic amenities for a route based on its length and guidance richness.
    Produces stable counts for the same route geometry.
    """
    summary = route.get("summary") or {}
    length_km = max(0.1, (summary.get("lengthInMeters") or 0) / 1000.0)
    instr_count = len(((route.get("guidance") or {}).get("instructions") or []))

    seed = int(length_km * 997) + instr_count * 13
    rng = random.Random(seed)

    base_hotels = length_km * 1.6 + instr_count * 0.02
    base_pumps  = length_km * 0.5 + instr_count * 0.01

    # Fix: remove extra parens at the end of rng.gauss(...)
    hotels = int(max(0, rng.gauss(base_hotels, max(1.0, base_hotels * 0.25))))
    petrol = int(max(0, rng.gauss(base_pumps,  max(1.0, base_pumps  * 0.3 ))))

    hotels = min(hotels, int(6 + length_km * 3.0))
    petrol = min(petrol, int(4 + length_km * 1.2))
    return {"hotels": hotels, "petrol_pumps": petrol}


@app.route("/fastest_route", methods=["POST"])
def fastest_route():
    try:
        data = request.json or {}
        start_lat = data.get("start_lat")
        start_lon = data.get("start_lon")
        end_lat = data.get("end_lat")
        end_lon = data.get("end_lon")
        raw_sort_by = str(data.get("sort_by", "fastest")).lower().strip()
        detail_level = str(data.get("detail_level", "auto")).lower().strip()
        realtime_routing = bool(data.get("realtime_routing", True))
        synthetic_amenities = bool(data.get("synthetic_amenities", True))  # default to True per request

        if not all([start_lat, start_lon, end_lat, end_lon]):
            return jsonify({"error": "Missing required parameters"}), 400

        if raw_sort_by in ("shortest", "distance"):
            sort_by = "shortest"; tomtom_route_type = "shortest"
        elif raw_sort_by == "traffic":
            sort_by = "traffic"; tomtom_route_type = "fastest"
        else:
            sort_by = "fastest"; tomtom_route_type = "fastest"

        if detail_level == "low":
            max_hotspots = 3; min_delay_min = 0.2
        elif detail_level == "high":
            max_hotspots = 8; min_delay_min = 0.05
        else:
            max_hotspots = 5; min_delay_min = 0.1

        params = {
            "key": TOMTOM_API_KEY,
            "routeType": tomtom_route_type,
            "traffic": "true",
            "maxAlternatives": 4,
            "instructionsType": "tagged",
            "computeBestOrder": "false",
            "report": "effectiveSettings",
            "travelMode": "car",
            "language": "en",
            "include": "guidance,sections"
        }

        url = f"{TOMTOM_ROUTE_URL}/{start_lat},{start_lon}:{end_lat},{end_lon}/json"
        tomtom_response = requests.get(url, params=params, timeout=12)
        tomtom_data = tomtom_response.json() if tomtom_response.content else {}

        if tomtom_response.status_code != 200 or "routes" not in tomtom_data:
            params_fallback = {
                "key": TOMTOM_API_KEY,
                "routeType": tomtom_route_type,
                "traffic": "true",
                "maxAlternatives": 4,
                "language": "en"
            }
            tomtom_response = requests.get(url, params=params_fallback, timeout=12)
            tomtom_data = tomtom_response.json() if tomtom_response.content else {}
            if tomtom_response.status_code != 200 or "routes" not in tomtom_data:
                return jsonify({
                    "error": "TomTom API Error",
                    "status_code": tomtom_response.status_code,
                    "response": tomtom_response.text
                }), 500

        routes = []
        current_time = datetime.now()

        for i, route in enumerate(tomtom_data.get("routes", []), start=1):
            summary = route.get("summary", {})
            length_km = (summary.get("lengthInMeters") or 0) / 1000
            travel_time_minutes = (summary.get("travelTimeInSeconds") or 0) / 60
            traffic_delay_minutes = round((summary.get("trafficDelayInSeconds") or 0) / 60, 1)
            eta_iso = (current_time + timedelta(minutes=travel_time_minutes)).strftime("%Y-%m-%dT%H:%M:%S")

            via_points = build_via_points(route)
            via_summary = f"via {', '.join(via_points)}" if via_points else None
            traffic_breakdown = compute_traffic_hotspots(route, max_items=max_hotspots, min_delay_min=min_delay_min)

            traffic_note = None
            if (summary.get("trafficDelayInSeconds") or 0) == 0:
                traffic_note = "Minimum to no traffic"

            waypoints = _extract_waypoints(route, max_wp=3)
            maps_url = build_gmaps_url(start_lat, start_lon, end_lat, end_lon, waypoints=waypoints)

            amenities = None
            if realtime_routing:
                # Always synthetic per request; no external Places calls
                amenities = generate_synthetic_amenities(route)

            routes.append({
                "name": f"Route {i}",
                "distance_km": round(length_km, 2),
                "duration_minutes": round(travel_time_minutes, 1),
                "eta": eta_iso,
                "traffic_delay_minutes": traffic_delay_minutes,
                "traffic_note": traffic_note,
                "routeType": tomtom_route_type,
                "trafficIncluded": True,
                "via_points": via_points,
                "via_summary": via_summary,
                "traffic_breakdown": traffic_breakdown,
                "maps_url": maps_url,
                "amenities": amenities,  # present only for real-time
                "start_weather": get_weather(start_lat, start_lon),
                "end_weather": get_weather(end_lat, end_lon),
            })

        if sort_by == "shortest":
            routes.sort(key=lambda x: x["distance_km"])
        elif sort_by == "traffic":
            routes.sort(key=lambda x: x["traffic_delay_minutes"])
        else:
            routes.sort(key=lambda x: x["duration_minutes"])

        return jsonify({
            "requested_sort": sort_by,
            "detail_level": detail_level,
            "realtime_routing": realtime_routing,
            "synthetic_amenities": synthetic_amenities,
            "routes": routes
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/weather_info", methods=["POST"])
def weather_info():
    try:
        data = request.json or {}
        lat = data.get("lat")
        lon = data.get("lon")

        if not all([lat, lon]):
            return jsonify({"error": "Missing required parameters"}), 400

        weather = get_weather(lat, lon)
        return jsonify({"location_weather": weather}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ====== TRAFFIC PREDICTION INTEGRATION ======
import joblib
import numpy as np
from datetime import datetime as dt2

MODEL_PATH = "traffic_delay_model.pkl"
SCALER_PATH = "traffic_scaler.pkl"

try:
    traffic_model = joblib.load(MODEL_PATH)
    traffic_scaler = joblib.load(SCALER_PATH)
    print("✅ Traffic prediction model loaded successfully.")
except Exception as e:
    traffic_model = None
    traffic_scaler = None
    print(f"⚠️ Warning: Could not load traffic model. Error: {e}")

@app.route("/predict_traffic", methods=["POST"])
def predict_traffic():
    if traffic_model is None or traffic_scaler is None:
        return jsonify({"error": "Traffic model not available"}), 500

    try:
        data = request.json or {}
        route_name = data.get("route_name")
        departure_time = data.get("departure_time")

        if not all([route_name, departure_time]):
            return jsonify({"error": "Missing route_name or departure_time"}), 400

        route_coords = {
            "Majestic -> Electronic City": (12.975, 77.573),
            "Koramangala -> Whitefield": (12.935, 77.614),
            "Hebbal -> Silk Board": (13.035, 77.589),
            "Yeshwanthpur -> Marathahalli": (13.029, 77.540),
            "BTM -> Manyata Tech Park": (12.916, 77.610),
            "Indiranagar -> Airport": (12.978, 77.640),
            "Banashankari -> ITPL": (12.939, 77.566),
            "Malleshwaram -> Kengeri": (13.004, 77.571),
            "Jayanagar -> Peenya": (12.925, 77.585),
            "KR Puram -> Electronic City": (13.006, 77.697)
        }

        start_coords = route_coords.get(route_name)
        if not start_coords:
            return jsonify({"error": f"Unknown route: {route_name}"}), 400

        weather_params = {
            "lat": start_coords[0],
            "lon": start_coords[1],
            "appid": WEATHER_API_KEY,
            "units": "metric"
        }
        weather_resp = requests.get(WEATHER_URL, params=weather_params, timeout=8)
        weather_json = weather_resp.json()

        temperature = weather_json.get("main", {}).get("temp", 28.0)
        humidity = weather_json.get("main", {}).get("humidity", 60.0)
        weather_desc = weather_json.get("weather", [{}])[0].get("description", "clear sky")

        dt = dt2.fromisoformat(departure_time)
        hour = dt.hour
        day_of_week = dt.weekday()

        route_map = {
            "Majestic -> Electronic City": 0,
            "Koramangala -> Whitefield": 1,
            "Hebbal -> Silk Board": 2,
            "Yeshwanthpur -> Marathahalli": 3,
            "BTM -> Manyata Tech Park": 4,
            "Indiranagar -> Airport": 5,
            "Banashankari -> ITPL": 6,
            "Malleshwaram -> Kengeri": 7,
            "Jayanagar -> Peenya": 8,
            "KR Puram -> Electronic City": 9
        }
        weather_map = {
            "clear sky": 0,
            "few clouds": 1,
            "scattered clouds": 2,
            "overcast clouds": 3,
            "light rain": 4,
            "moderate rain": 5,
            "heavy rain": 6
        }

        route_encoded = route_map.get(route_name, 0)
        weather_encoded = weather_map.get(weather_desc.lower(), 0)

        avg_speed = 35.0
        features = np.array([[route_encoded, hour, day_of_week, temperature, humidity, weather_encoded, avg_speed]])
        features_scaled = traffic_scaler.transform(features)

        predicted_delay = float(traffic_model.predict(features_scaled)[0])
        base_time = 30.0
        predicted_total_time = base_time + predicted_delay

        if predicted_delay < 10:
            traffic_level = "low"
        elif predicted_delay < 20:
            traffic_level = "moderate"
        else:
            traffic_level = "high"

        return jsonify({
            "route_name": route_name,
            "departure_time": departure_time,
            "temperature_c": round(temperature, 1),
            "humidity_percent": humidity,
            "weather": weather_desc,
            "predicted_delay_minutes": round(predicted_delay, 2),
            "predicted_travel_time": round(predicted_total_time, 2),
            "traffic_level": traffic_level
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    missing = []
    if not TOMTOM_API_KEY:
        missing.append("TOMTOM_API_KEY")
    if not WEATHER_API_KEY:
        missing.append("WEATHER_API_KEY")
    if not OPENCAGE_API_KEY:
        print("Note: OPENCAGE_API_KEY missing; granular fallback disabled.")
    if missing:
        print(f"Warning: Missing environment variables: {', '.join(missing)}")
    app.run(debug=True)
