import copy
import math
import os
from datetime import datetime, timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS


load_dotenv()

app = Flask(__name__)
CORS(app)

COLLEGE = {"lat": 12.9716, "lng": 77.5946, "name": "City Campus"}
SEED_ROUTES = [
    {
        "id": "R1",
        "name": "North Loop",
        "bus_id": "BUS-101",
        "base_speed_kmph": 28,
        "capacity": 44,
        "stops": [
            {"id": "R1S1", "name": "Hebbal Circle", "lat": 13.0358, "lng": 77.5970, "students_waiting": 9},
            {"id": "R1S2", "name": "Mekhri Junction", "lat": 13.0235, "lng": 77.5929, "students_waiting": 5},
            {"id": "R1S3", "name": "RT Nagar Gate", "lat": 13.0134, "lng": 77.5948, "students_waiting": 4},
            {"id": "R1S4", "name": "Palace Grounds", "lat": 12.9980, "lng": 77.5921, "students_waiting": 7},
            {"id": "R1S5", "name": "City Campus", "lat": 12.9716, "lng": 77.5946, "students_waiting": 0},
        ],
    },
    {
        "id": "R2",
        "name": "East Express",
        "bus_id": "BUS-202",
        "base_speed_kmph": 32,
        "capacity": 40,
        "stops": [
            {"id": "R2S1", "name": "KR Puram", "lat": 12.9996, "lng": 77.6967, "students_waiting": 10},
            {"id": "R2S2", "name": "Tin Factory", "lat": 12.9960, "lng": 77.6603, "students_waiting": 8},
            {"id": "R2S3", "name": "Indiranagar 100ft", "lat": 12.9784, "lng": 77.6408, "students_waiting": 6},
            {"id": "R2S4", "name": "MG Road Metro", "lat": 12.9755, "lng": 77.6076, "students_waiting": 3},
            {"id": "R2S5", "name": "City Campus", "lat": 12.9716, "lng": 77.5946, "students_waiting": 0},
        ],
    },
    {
        "id": "R3",
        "name": "South Connector",
        "bus_id": "BUS-303",
        "base_speed_kmph": 26,
        "capacity": 38,
        "stops": [
            {"id": "R3S1", "name": "JP Nagar", "lat": 12.9077, "lng": 77.5850, "students_waiting": 12},
            {"id": "R3S2", "name": "Banashankari", "lat": 12.9250, "lng": 77.5468, "students_waiting": 7},
            {"id": "R3S3", "name": "Lalbagh West", "lat": 12.9507, "lng": 77.5848, "students_waiting": 5},
            {"id": "R3S4", "name": "Corporation", "lat": 12.9671, "lng": 77.5867, "students_waiting": 4},
            {"id": "R3S5", "name": "City Campus", "lat": 12.9716, "lng": 77.5946, "students_waiting": 0},
        ],
    },
]


def haversine_km(a, b):
    radius = 6371
    lat1, lon1 = math.radians(a["lat"]), math.radians(a["lng"])
    lat2, lon2 = math.radians(b["lat"]), math.radians(b["lng"])
    d_lat, d_lon = lat2 - lat1, lon2 - lon1
    val = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(val), math.sqrt(1 - val))


def interpolate(start, end, ratio):
    return {
        "lat": start["lat"] + (end["lat"] - start["lat"]) * ratio,
        "lng": start["lng"] + (end["lng"] - start["lng"]) * ratio,
    }


def eta_minutes(distance_km, speed_kmph):
    return round((distance_km / max(speed_kmph, 8)) * 60)


class TransitEngine:
    def __init__(self):
        self.routes = {}
        self.emergencies = []
        for seed in SEED_ROUTES:
            route = copy.deepcopy(seed)
            route["bus"] = {
                "speed_kmph": route["base_speed_kmph"],
                "segment_index": 0,
                "progress": 0.18,
                "paused": False,
                "last_updated": datetime.utcnow(),
                "delay_minutes": 0,
            }
            route["active_stop_ids"] = [stop["id"] for stop in route["stops"][:-1]]
            route["check_ins"] = []
            route["alerts"] = [self._alert("info", f"{route['bus_id']} is operating normally.")]
            self.routes[route["id"]] = route

    def _alert(self, kind, message):
        return {"type": kind, "message": message, "timestamp": datetime.utcnow().isoformat() + "Z"}

    def _get(self, route_id):
        route = self.routes.get(route_id)
        if not route:
            return None, (jsonify({"error": f"Route {route_id} not found"}), 404)
        return route, None

    def _append_alert(self, route, kind, message):
        route["alerts"].append(self._alert(kind, message))
        route["alerts"] = route["alerts"][-15:]

    def _bus_position(self, route):
        bus = route["bus"]
        stops = route["stops"]
        start = stops[bus["segment_index"]]
        end = stops[min(bus["segment_index"] + 1, len(stops) - 1)]
        return interpolate(start, end, bus["progress"])

    def _distance_to_stop(self, route, stop_idx):
        bus = route["bus"]
        if stop_idx <= bus["segment_index"]:
            return 0
        pos = self._bus_position(route)
        stops = route["stops"]
        distance = haversine_km(pos, stops[bus["segment_index"] + 1])
        for idx in range(bus["segment_index"] + 1, stop_idx):
            distance += haversine_km(stops[idx], stops[idx + 1])
        return distance

    def _refresh_skip_logic(self, route):
        active = []
        now = datetime.utcnow()
        for stop in route["stops"][:-1]:
            recent = [
                item for item in route["check_ins"]
                if item["stop_id"] == stop["id"] and now - datetime.fromisoformat(item["timestamp"].replace("Z", "")) < timedelta(minutes=35)
            ]
            if recent or stop["students_waiting"] >= 6:
                active.append(stop["id"])
        removed = set(route["active_stop_ids"]) - set(active)
        for stop_id in removed:
            stop_name = next(stop["name"] for stop in route["stops"] if stop["id"] == stop_id)
            self._append_alert(route, "warning", f"{stop_name} will be skipped due to no active check-ins.")
        route["active_stop_ids"] = active

    def _advance(self, route, elapsed_seconds=None):
        bus = route["bus"]
        if bus["paused"]:
            bus["last_updated"] = datetime.utcnow()
            return
        now = datetime.utcnow()
        elapsed = elapsed_seconds if elapsed_seconds is not None else (now - bus["last_updated"]).total_seconds()
        bus["last_updated"] = now
        while elapsed > 0:
            idx = bus["segment_index"]
            if idx >= len(route["stops"]) - 1:
                bus["segment_index"] = 0
                bus["progress"] = 0.0
                idx = 0
            seg_km = max(haversine_km(route["stops"][idx], route["stops"][idx + 1]), 0.05)
            seg_seconds = (seg_km / max(bus["speed_kmph"], 8)) * 3600
            remaining = max(seg_seconds * (1 - bus["progress"]), 1)
            if elapsed >= remaining:
                elapsed -= remaining
                bus["segment_index"] += 1
                bus["progress"] = 0.0
                if bus["segment_index"] >= len(route["stops"]) - 1:
                    bus["segment_index"] = 0
                    self._append_alert(route, "info", f"{route['bus_id']} restarted the loop.")
            else:
                bus["progress"] += elapsed / seg_seconds
                elapsed = 0
        self._refresh_skip_logic(route)

    def _next_stop(self, route):
        current = route["bus"]["segment_index"]
        for idx in range(current + 1, len(route["stops"])):
            stop = route["stops"][idx]
            if idx == len(route["stops"]) - 1 or stop["id"] in route["active_stop_ids"]:
                return idx, stop
        return len(route["stops"]) - 1, route["stops"][-1]

    def _crowd(self, route):
        demand = sum(stop["students_waiting"] for stop in route["stops"][:-1])
        percent = min(round((demand / route["capacity"]) * 100), 100)
        if percent < 35:
            level = "Empty"
        elif percent < 75:
            level = "Moderate"
        else:
            level = "Full"
        return {"route_id": route["id"], "occupancy_percent": percent, "crowd_level": level}

    def summary(self, route):
        self._advance(route)
        next_idx, next_stop = self._next_stop(route)
        return {
            "id": route["id"],
            "name": route["name"],
            "bus_id": route["bus_id"],
            "capacity": route["capacity"],
            "college": COLLEGE,
            "stops": route["stops"],
            "active_stop_ids": route["active_stop_ids"],
            "bus": {**route["bus"], "position": self._bus_position(route)},
            "next_stop": next_stop,
            "next_stop_eta_minutes": eta_minutes(self._distance_to_stop(route, next_idx), route["bus"]["speed_kmph"]),
            "crowd_level": self._crowd(route)["crowd_level"],
        }

    def routes_payload(self):
        return [self.summary(route) for route in self.routes.values()]

    def nearest_stop(self, lat, lng):
        user = {"lat": lat, "lng": lng}
        best = None
        for route in self.routes.values():
            self._advance(route)
            for idx, stop in enumerate(route["stops"][:-1]):
                distance = haversine_km(user, stop)
                walking = round((distance / 4.5) * 60)
                bus_eta = eta_minutes(self._distance_to_stop(route, idx), route["bus"]["speed_kmph"])
                candidate = {
                    "route_id": route["id"],
                    "route_name": route["name"],
                    "stop_id": stop["id"],
                    "stop_name": stop["name"],
                    "distance_km": round(distance, 2),
                    "walking_minutes": walking,
                    "bus_eta_minutes": bus_eta,
                    "leave_now_in_minutes": max(bus_eta - walking, 0),
                    "recommended": bus_eta - walking <= 5,
                }
                if best is None or candidate["distance_km"] < best["distance_km"]:
                    best = candidate
        return best

    def transport_options(self, route):
        next_idx, _ = self._next_stop(route)
        bus_time = eta_minutes(self._distance_to_stop(route, next_idx), route["bus"]["speed_kmph"]) + 18
        options = [
            {"mode": "Bus", "time_minutes": bus_time, "cost_inr": 35, "risk": "Low", "score": 92 if not route["bus"]["paused"] else 68},
            {"mode": "Metro", "time_minutes": max(bus_time - 2, 24), "cost_inr": 48, "risk": "Very Low", "score": 86},
            {"mode": "Auto", "time_minutes": 26 + route["bus"]["delay_minutes"], "cost_inr": 150, "risk": "Medium", "score": 74},
        ]
        best = max(options, key=lambda item: item["score"])
        return {
            "route_id": route["id"],
            "best_option": best["mode"],
            "missed_bus_recovery": {
                "next_bus_in_minutes": max(bus_time - 6, 8),
                "alternative_transport": "Metro" if best["mode"] != "Metro" else "Auto",
                "estimated_arrival_to_college_minutes": min(item["time_minutes"] for item in options),
            },
            "options": options,
        }


engine = TransitEngine()


@app.get("/api/routes")
def get_routes():
    return jsonify(engine.routes_payload())


@app.get("/api/routes/<route_id>")
def get_route(route_id):
    route, error = engine._get(route_id)
    return error or jsonify(engine.summary(route))


@app.get("/api/bus-location/<route_id>")
def get_bus_location(route_id):
    route, error = engine._get(route_id)
    if error:
        return error
    engine._advance(route)
    pos = engine._bus_position(route)
    return jsonify(
        {
            "route_id": route_id,
            "bus_id": route["bus_id"],
            "speed_kmph": route["bus"]["speed_kmph"],
            "paused": route["bus"]["paused"],
            "lat": pos["lat"],
            "lng": pos["lng"],
            "segment_index": route["bus"]["segment_index"],
            "progress": round(route["bus"]["progress"], 3),
        }
    )


@app.post("/api/bus-move/<route_id>")
def move_bus(route_id):
    route, error = engine._get(route_id)
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    if "speed_kmph" in payload:
        route["bus"]["speed_kmph"] = float(payload["speed_kmph"])
    engine._advance(route, float(payload.get("seconds", 30)))
    return jsonify({"message": f"{route['bus_id']} moved successfully.", "bus": engine.summary(route)["bus"]})


@app.get("/api/eta/<route_id>")
def get_eta(route_id):
    route, error = engine._get(route_id)
    if error:
        return error
    engine._advance(route)
    next_idx, next_stop = engine._next_stop(route)
    return jsonify(
        {
            "route_id": route_id,
            "next_stop": next_stop,
            "next_stop_eta_minutes": eta_minutes(engine._distance_to_stop(route, next_idx), route["bus"]["speed_kmph"]),
            "stops": [
                {"stop_id": stop["id"], "stop_name": stop["name"], "eta_minutes": eta_minutes(engine._distance_to_stop(route, idx), route["bus"]["speed_kmph"])}
                for idx, stop in enumerate(route["stops"][1:], start=1)
            ],
        }
    )


@app.post("/api/nearest-stop")
def nearest_stop():
    payload = request.get_json(silent=True) or {}
    if "lat" not in payload or "lng" not in payload:
        return jsonify({"error": "lat and lng are required"}), 400
    return jsonify(engine.nearest_stop(float(payload["lat"]), float(payload["lng"])))


@app.post("/api/check-in")
def check_in():
    payload = request.get_json(silent=True) or {}
    if "route_id" not in payload or "stop_id" not in payload:
        return jsonify({"error": "route_id and stop_id are required"}), 400
    route, error = engine._get(payload["route_id"])
    if error:
        return error
    stop = next((item for item in route["stops"] if item["id"] == payload["stop_id"]), None)
    if not stop:
        return jsonify({"error": "stop_id not found"}), 404
    item = {
        "student_id": payload.get("student_id", f"student-{len(route['check_ins']) + 1}"),
        "stop_id": payload["stop_id"],
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    route["check_ins"].append(item)
    stop["students_waiting"] += 1
    engine._refresh_skip_logic(route)
    engine._append_alert(route, "success", f"Check-in received for {stop['name']}.")
    return jsonify({"message": "Check-in successful.", "check_in": item, **engine._crowd(route)})


@app.get("/api/crowd-level/<route_id>")
def crowd_level(route_id):
    route, error = engine._get(route_id)
    return error or jsonify(engine._crowd(route))


@app.get("/api/transport-options")
def transport_options():
    route_id = request.args.get("route_id", "R1")
    route, error = engine._get(route_id)
    return error or jsonify(engine.transport_options(route))


@app.post("/api/emergency")
def emergency():
    payload = request.get_json(silent=True) or {}
    required = {"type", "bus_id", "route_id", "location"}
    if not required.issubset(payload):
        return jsonify({"error": "type, bus_id, route_id and location are required"}), 400
    item = {
        "id": f"EMG-{len(engine.emergencies) + 1:03d}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        **payload,
    }
    engine.emergencies.append(item)
    route = engine.routes.get(payload["route_id"])
    if route:
        engine._append_alert(route, "danger", f"Emergency reported: {payload['type']} on {route['bus_id']}.")
    return jsonify({"message": "Emergency alert stored.", "emergency": item}), 201


@app.post("/api/control/pause/<route_id>")
def pause(route_id):
    route, error = engine._get(route_id)
    if error:
        return error
    route["bus"]["paused"] = True
    route["bus"]["delay_minutes"] += 5
    engine._append_alert(route, "warning", f"{route['bus_id']} paused by admin.")
    return jsonify({"message": f"{route['bus_id']} paused.", "route_id": route_id})


@app.post("/api/control/resume/<route_id>")
def resume(route_id):
    route, error = engine._get(route_id)
    if error:
        return error
    route["bus"]["paused"] = False
    route["bus"]["last_updated"] = datetime.utcnow()
    engine._append_alert(route, "success", f"{route['bus_id']} resumed.")
    return jsonify({"message": f"{route['bus_id']} resumed.", "route_id": route_id})


@app.post("/api/control/change-route")
def change_route():
    payload = request.get_json(silent=True) or {}
    if "route_id" not in payload:
        return jsonify({"error": "route_id is required"}), 400
    route, error = engine._get(payload["route_id"])
    if error:
        return error
    stop = payload.get(
        "new_stop",
        {
            "id": f"{route['id']}DX",
            "name": "Temporary Diversion Point",
            "lat": route["stops"][1]["lat"] + 0.004,
            "lng": route["stops"][1]["lng"] + 0.004,
            "students_waiting": 4,
        },
    )
    route["stops"].insert(2, stop)
    route["active_stop_ids"].append(stop["id"])
    engine._append_alert(route, "warning", f"Route changed. New pickup point: {stop['name']}.")
    return jsonify({"message": "Route updated successfully.", "route": engine.summary(route)})


@app.get("/api/alerts/<route_id>")
def alerts(route_id):
    route, error = engine._get(route_id)
    return error or jsonify({"route_id": route_id, "alerts": route["alerts"][-10:]})


@app.get("/api/analytics")
def analytics():
    summaries = []
    late_students = 0
    total_delay = 0
    for route in engine.routes.values():
        engine._advance(route)
        route_late = sum(1 for stop in route["stops"][:-1] if stop["students_waiting"] > 8)
        late_students += route_late
        total_delay += route["bus"]["delay_minutes"]
        summaries.append(
            {
                "route_id": route["id"],
                "route_name": route["name"],
                "average_delay_minutes": route["bus"]["delay_minutes"],
                "late_students": route_late,
                "route_efficiency_score": max(100 - route["bus"]["delay_minutes"] * 7 - len(route["alerts"]), 55),
                "check_ins_today": len(route["check_ins"]),
            }
        )
    return jsonify(
        {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "network_summary": {
                "total_routes": len(engine.routes),
                "late_students": late_students,
                "total_delay_minutes": total_delay,
                "active_emergencies": len(engine.emergencies),
            },
            "routes": summaries,
            "monetization": {
                "college_subscription_range_inr": "20-100/student",
                "premium_features": ["priority alerts", "seat confidence", "multi-modal recovery"],
                "partner_opportunities": ["metro passes", "auto dispatch", "local ads"],
            },
        }
    )


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "google_api_key_loaded": bool(os.getenv("GOOGLE_API_KEY"))})


if __name__ == "__main__":
    app.run(debug=True)
