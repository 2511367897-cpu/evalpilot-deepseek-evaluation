.PHONY: install run test demo

install:
	pip install -r requirements.txt

run:
	uvicorn app.main:app --reload

test:
	pytest -q

demo:
	python -m app.offline_demo
