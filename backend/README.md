# TWIGGY GENIE Backend - Phase 1

## Windows PowerShell setup

```powershell
cd C:\6136\PLACEMENTS-2026\WHATSAPP\ACCIOJOB\twiggy-genie\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python seed_database.py
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Tests

```powershell
cd C:\6136\PLACEMENTS-2026\WHATSAPP\ACCIOJOB\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
pytest -q
```

Set a strong `JWT_SECRET` in `.env` for non-development use. The supplied dataset is read from `DATASET_DIR` (default is the project `dataset` directory).
