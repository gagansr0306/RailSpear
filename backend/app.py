"""Flask API and web server for LocoAnalytics."""
import csv
import io
import json
import os

from flask import Flask, Response, jsonify, request, send_from_directory

from . import analysis, db, samples

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(db_path: str | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload limit
    path = db_path or os.environ.get("LOCO_DB") or os.path.join(ROOT, "data", "locoanalytics.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    db.init_db(path)

    def detail(row: dict) -> dict:
        data = json.loads(row["result"])
        data.update({"id": row["id"], "name": row["name"], "created_at": row["created_at"]})
        return data

    def process(name: str, text: str, config: dict | None):
        result = analysis.analyse(analysis.load_dataframe(text), config)
        trip_id = db.save_trip(path, name, text, result)
        return detail(db.get_trip(path, trip_id))

    def read_config():
        if request.is_json:
            return request.get_json(silent=True) or {}
        try:
            return json.loads(request.form.get("config", "{}") or "{}")
        except json.JSONDecodeError:
            raise analysis.DataError("Settings were not valid JSON.")

    @app.after_request
    def allow_local_pages(resp):
        origin = request.headers.get("Origin", "")
        if request.path.startswith("/api/") and origin.startswith(("http://127.0.0.1", "http://localhost")):
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
            resp.headers["Vary"] = "Origin"
        return resp

    @app.get("/")
    def index():
        return send_from_directory(os.path.join(ROOT, "frontend"), "index.html")

    @app.get("/css/<path:filename>")
    def css_files(filename):
        return send_from_directory(os.path.join(ROOT, "frontend", "css"), filename)

    @app.get("/js/<path:filename>")
    def js_files(filename):
        return send_from_directory(os.path.join(ROOT, "frontend", "js"), filename)

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/trips")
    def list_trips():
        return jsonify(db.list_trips(path))

    @app.post("/api/trips")
    def upload_trip():
        file = request.files.get("file")
        if file is None or not file.filename:
            raise analysis.DataError("Choose a CSV file to upload.")
        if not file.filename.lower().endswith(".csv"):
            raise analysis.DataError("Only .csv files are supported.")
        text = file.read().decode("utf-8-sig", errors="replace")
        return jsonify(process(file.filename, text, read_config())), 201

    @app.post("/api/samples/<variant>")
    def add_sample(variant):
        if variant not in samples.KEYFRAMES:
            return jsonify(error="Unknown sample trip."), 404
        return jsonify(process(samples.sample_name(variant), samples.sample_csv(variant), read_config())), 201

    @app.get("/api/trips/<int:trip_id>")
    def get_trip(trip_id):
        row = db.get_trip(path, trip_id)
        if not row:
            return jsonify(error="Trip not found."), 404
        return jsonify(detail(row))

    @app.post("/api/trips/<int:trip_id>/rerun")
    def rerun(trip_id):
        row = db.get_trip(path, trip_id)
        if not row:
            return jsonify(error="Trip not found."), 404
        return jsonify(process(row["name"], row["raw_csv"], read_config()))

    @app.get("/api/trips/<int:trip_id>/events.csv")
    def export_events(trip_id):
        row = db.get_trip(path, trip_id)
        if not row:
            return jsonify(error="Trip not found."), 404
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["type", "start_s", "end_s", "magnitude", "detail"])
        for e in json.loads(row["result"])["events"]:
            writer.writerow([e["type"], e["t"], e["end"], e["mag"], e["detail"]])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=trip-{trip_id}-events.csv"})

    @app.delete("/api/trips/<int:trip_id>")
    def delete_trip(trip_id):
        if not db.delete_trip(path, trip_id):
            return jsonify(error="Trip not found."), 404
        return "", 204

    @app.delete("/api/trips")
    def delete_all():
        db.delete_all(path)
        return "", 204

    @app.errorhandler(analysis.DataError)
    def bad_data(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="The file is larger than the 10 MB limit."), 413

    return app