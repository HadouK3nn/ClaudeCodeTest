@echo off
cd /d "%~dp0"
py -W ignore scraper.py >> scraper_log.txt 2>&1
