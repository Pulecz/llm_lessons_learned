# Written by `make adopt` of llm_slop_rules. Bare `make` prints help.
.DEFAULT_GOAL := help
# The standard's settings (prose width, a fork's skip list, ...) live in standard.toml.
include standard.mk
# release-check: PUBLIC_RELEASE_STANDARD names llm_slop_rules' release/ folder when it is not ../llm_slop_rules/release.
include release.mk

.PHONY: help check links
help: ## list targets (default; builds nothing)
	@grep -hE '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk '{ printf "  %-13s %s\n", substr($$0, 1, index($$0, ":") - 1), substr($$0, index($$0, " ## ") + 4) }'

check: docs-check links ## what a commit must pass: the documents and every link

links: ## every relative link leads to a file and a heading
	@python -I -B scripts/links.py
