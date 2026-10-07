#!/usr/bin/env bash
set -e

echo "=========================================================="
echo " NexGen Traffic Controller - Deployment & Launch Script   "
echo " Operational City: Nagpur, Maharashtra, India             "
echo "=========================================================="

# Check Python version
if ! command -v python3 &> /dev/null; then
    echo "[!] Python 3 not found. Please install Python 3.10+."
    exit 1
fi

echo "[*] Creating/Verifying virtual environment..."
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi

source .venv/bin/activate

echo "[*] Installing production dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "[*] Initializing & seeding Nagpur City database..."
python3 -c "from nexgen.apps.api.database import SessionLocal, init_db; init_db(); from nexgen.apps.api.seed_data import seed_database; db = SessionLocal(); seed_database(db); db.close(); print('[✓] Nagpur City data seeded successfully.')"

echo "[*] Running test suite pre-flight check..."
pytest nexgen/tests -v

echo "[*] Starting production server on port ${PORT:-8000}..."
exec uvicorn nexgen.apps.api.main:app --host 0.0.0.0 --port ${PORT:-8000}
