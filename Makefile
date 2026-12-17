.PHONY: test demo docker-up

test:
	pytest tests -v

demo:
	python run_demo.py

docker-up:
	docker compose up --build
