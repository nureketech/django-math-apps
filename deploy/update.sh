#!/usr/bin/env bash
# ТүсінМат-ты GitHub-тағы соңғы нұсқаға жаңарту (серверде, жоба папкасында):
#   bash deploy/update.sh
# Қадамдар: git pull → тәуелділіктер → миграция → статикалық файлдар → тексеру → қайта іске қосу.
set -euo pipefail

cd "$(dirname "$0")/.."

echo "→ GitHub-тан жаңарту"
git pull --ff-only

echo "→ Тәуелділіктер"
.venv/bin/pip install --quiet -r requirements.txt

echo "→ Дерекқор миграциясы"
.venv/bin/python manage.py migrate --noinput

echo "→ Статикалық файлдар"
.venv/bin/python manage.py collectstatic --noinput --verbosity 0

echo "→ Тексеру белгілерін жаңарту (тексеруші өзгерген болса)"
.venv/bin/python manage.py recheck_cards

echo "→ Django баптауларын тексеру"
.venv/bin/python manage.py check

echo "→ Қайта іске қосу"
sudo systemctl restart tusinmat
sleep 2
systemctl is-active --quiet tusinmat && echo "✓ Дайын: сайт жаңартылды" || { echo "✗ Қызмет іске қосылмады: journalctl -u tusinmat -n 50"; exit 1; }
