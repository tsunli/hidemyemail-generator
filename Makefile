.PHONY: help install login sync generate generate10

UV ?= uv
COUNT ?= 10

help:
	@printf '%s\n' \
		'make install      # install dependencies with uv' \
		'make login        # login and refresh headers.txt' \
		'make sync         # sync existing aliases into emails.txt' \
		'make generate     # generate COUNT aliases (default COUNT=10)' \
		'make generate10   # generate 10 aliases'

install:
	$(UV) sync

login:
	$(UV) run main.py login

sync:
	$(UV) run main.py sync

generate:
	$(UV) run main.py generate --count $(COUNT)

generate10:
	$(UV) run main.py generate --count 10
