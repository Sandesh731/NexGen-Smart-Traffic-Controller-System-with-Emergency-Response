@echo off
echo ==========================================================
echo  NexGen Traffic Controller - Windows Deployment & Launch
echo  Operational City: Nagpur, Maharashtra, India
echo ==========================================================

if not exist .venv (
    echo [*] Creating virtual environment...
    python -m venv .venv
)

echo [*] Activating virtual environment...
call .venv\Scripts\activate.bat

echo [*] Installing production dependencies...
pip install -r requirements.txt

echo [*] Seeding Nagpur City entities...
python -c "from nexgen.apps.api.database import SessionLocal, init_db; init_db(); from nexgen.apps.api.seed_data import seed_database; db = SessionLocal(); seed_database(db); db.close(); print('[*] Nagpur City data seeded.')"

echo [*] Executing verification tests...
pytest nexgen/tests -v

echo [*] Launching NexGen Traffic Management Server on http://localhost:8000...
uvicorn nexgen.apps.api.main:app --host 127.0.0.1 --port 8000
