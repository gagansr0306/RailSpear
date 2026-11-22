# RailSpear

**Speed Evaluation and Analysis Application**
Mysuru Division · South Western Railway 
RailSpear studies recorded speed and location data from a locomotive journey and prepares a clear safety and performance report covering speed-limit compliance, braking and acceleration behaviour, halts, and an overall trip score.

> RailSpear is an analysis and reporting tool. It works only on recorded RTIS speed and GPS data, needs no additional hardware, and does not control the locomotive, brakes or traction.

## Features

- Detects overspeed, harsh braking, sudden acceleration and prolonged idle
- Plots the journey route and marks where each event occurred
- Keeps a journey-wise record with a comparison dashboard
- Produces a PDF report and an events export for records
- Adjustable detection settings (speed limit, harsh acceleration, harsh braking, idle time)
- Accessibility options: text size controls and light, dark and high-contrast themes

## How it works

1. Upload one or more CSV files with a speed column (km/h). Time, latitude and longitude columns are optional, and latitude and longitude enable the route map.
2. Set the detection thresholds to match the section's speed restriction and operating norms.
3. View the journey report: trip score, maximum and average speed, distance, event table, speed chart and route map.
4. Download the PDF report or the events export.

## Tech stack

- Python (Flask)
- HTML, CSS and JavaScript
- SQLite for journey records

## Run locally

1. Clone the project and open the folder:

```bash
git clone https://github.com/gagansr0306/RailSpear.git
cd RailSpear
```

2. Create and activate a virtual environment (Windows):

```bash
python -m venv venv
venv\Scripts\activate
```

3. Install the requirements:

```bash
pip install -r requirements.txt
```

4. Start the application:

```bash
python run.py
```

5. Open http://127.0.0.1:5000 in your browser.

## Project structure

```
RailSpear/
├── backend/        Flask backend (analysis, database, sample trips)
├── frontend/       Web pages, CSS and JavaScript
├── data/           Local database (created on first run)
├── sample_data/    Sample trip CSV files
├── tests/          Automated tests
├── requirements.txt
└── run.py          Starts the application
```

## Disclaimer

This is a prototype application developed for academic and evaluation purposes. Results should be verified before any operational use.

## Version

1.0, last updated 22 November 2026