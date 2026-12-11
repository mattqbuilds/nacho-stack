@echo off
REM Product Price Monitor - Tick Script
REM Run this via Windows Task Scheduler every 6 hours

cd /d "%~dp0"

REM Load the skill and run the monitor
python -c "
import sys
sys.path.insert(0, r'C:\Users\sidur\AppData\Local\hermes')
from hermes.skills import load_skill

skill = load_skill('product-price-monitor')
skill_path = '~/.hermes/price-watches/gigabyte-mc62-g40-monitor.json'
skill.tick(skill_path)
"