# HelmetGuard

Two-stage PPE helmet compliance monitoring system built with **FastAPI**, **Ultralytics YOLO**, **OpenCV**, **MongoDB**, and a static **HTML/CSS/JS** dashboard.

## Overview

HelmetGuard detects people in uploaded site images, evaluates helmet compliance using a two-stage detection pipeline (person detection + dedicated helmet PPE classification), stores inspection results and annotated images in MongoDB, and surfaces zone-level compliance metrics in a web dashboard.

## Project Structure

```text
HelmetGuard_Starter/
├── backend/
│   ├── app/
│   │   ├── models/
│   │   │   └── schemas.py          # Pydantic schemas
│   │   ├── routers/
│   │   │   ├── zones.py            # Zone CRUD endpoints
│   │   │   └── inspections.py      # Inspection, stats & annotated image endpoints
│   │   ├── services/
│   │   │   └── detector.py         # Two-stage person + helmet detector
│   │   ├── database.py             # MongoDB connection & indexes
│   │   └── main.py                 # FastAPI app, lifespan & static mount
│   └── static/
│       ├── index.html              # Web dashboard
│       ├── style.css
│       └── app.js
├── models/
│   └── helmet_detection.pt         # Dedicated helmet detection weights (ignored by git)
├── notebooks/                      # Experiment & evaluation notebooks
├── test_images/                    # Sample images & verification outputs
├── docker-compose.yml              # MongoDB 8.0 service
├── postman_collection.json         # API request collection
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment variable template
└── yolo11n.pt                      # Base person detection weights (ignored by git)
```

## Prerequisites

- **Python 3.11**
- **Docker** (for local MongoDB via `docker-compose.yml`) or an existing MongoDB instance
- Model weights placed at:
  - `yolo11n.pt` (project root)
  - `models/helmet_detection.pt`

## Setup (Windows PowerShell)

1. **Create and activate a virtual environment, then install dependencies:**

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**

   ```powershell
   Copy-Item .env.example .env
   ```

   Update `.env` if needed (defaults: `MONGODB_URI=mongodb://localhost:27017`, `MONGODB_DATABASE=helmetguard`, `MODEL_PATH=yolo11n.pt`).

3. **Start MongoDB:**

   ```powershell
   docker compose up -d
   ```

## Running the Application

Start the FastAPI server from the project root:

```powershell
uvicorn backend.app.main:app --reload
```

- **Dashboard:** `http://127.0.0.1:8000/`
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health Check:** `http://127.0.0.1:8000/health`

## API Endpoints

All resource endpoints are mounted under `/api/v1`:

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Check API, MongoDB, and model load status |
| `GET` | `/api/v1` | Basic API metadata |
| `POST` | `/api/v1/zones/` | Create a monitoring zone |
| `GET` | `/api/v1/zones/` | List all zones with inspection counts |
| `DELETE` | `/api/v1/zones/{zone_id}` | Delete a zone and its inspections |
| `POST` | `/api/v1/zones/{zone_id}/inspect` | Run PPE inspection on a JPEG/PNG image (max 5 MB, optional `conf_threshold` in `[0.2, 0.9]`) |
| `GET` | `/api/v1/zones/{zone_id}/inspections` | Retrieve inspection history for a zone |
| `GET` | `/api/v1/inspections/{inspection_id}/annotated` | Fetch the annotated result image |
| `GET` | `/api/v1/stats` | Retrieve aggregated compliance statistics |

## Testing & Notebooks

- **Postman:** Import `postman_collection.json` to run the API test suite.
- **Sample Data:** Reference images are located in `test_images/`.
- **Notebooks:** Experimentation and evaluation notes are in `notebooks/`.
