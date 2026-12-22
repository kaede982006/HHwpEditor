# HOffice 개발 명령. SPDX-License-Identifier: GPL-3.0-or-later
PYTHON ?= python3

.PHONY: run test build install uninstall clean

run:            ## 소스에서 바로 실행
	$(PYTHON) -m hoffice

test:           ## 모든 시험 (특정 시험: make test ONLY=hwp)
	$(PYTHON) tests/run.py $(ONLY)

build:          ## build/에 실행 폴더, tar.gz, deb 만들기
	$(PYTHON) packaging/build.py

install: build  ## 현재 사용자에게 설치
	build/HOffice-*/install.sh

uninstall:
	packaging/install.sh --uninstall

clean:
	rm -rf build
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
