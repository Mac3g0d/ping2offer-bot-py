.PHONY: setup up lint test migrate

setup:
	mise install
	mise run install

up:
	mise run up

lint:
	mise run lint

test:
	mise run test

migrate:
	uv run alembic upgrade head
