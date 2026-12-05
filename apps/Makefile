.PHONY: dev install seed test test-api test-pwa build reset
dev:        ## run API + PWA locally (seeds demo data on first run)
	./scripts/dev.sh
install:
	python3 -m venv .venv && .venv/bin/pip install -r api/requirements.txt -r api/requirements-farmer.txt && cd dcs-pwa && npm install
seed:       ## prints demo API keys and writes dcs-pwa/.env.local
	cd api && ../.venv/bin/python seed.py --write-env ../dcs-pwa/.env.local
reset:      ## delete the dev database and uploaded photos
	rm -rf api/dcs_dev.db api/dcs_media
test: test-api test-pwa
test-api:
	cd api && ../.venv/bin/python -m pytest -q
test-pwa:
	cd dcs-pwa && npm test
build:
	cd dcs-pwa && npm run build
