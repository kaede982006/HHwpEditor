# HHwpEditor 개발 명령. SPDX-License-Identifier: GPL-3.0-or-later
PYTHON ?= python3

.PHONY: run test studio build install uninstall clean

run:            ## 소스에서 바로 실행
	$(PYTHON) -m hhwpeditor

test:           ## 모든 시험 (고르기: make test ONLY=convert)
	$(PYTHON) tests/run.py $(ONLY)

studio:         ## 편집 화면(studio/)을 고친 뒤 다시 빌드 (Node.js 필요)
	$(PYTHON) packaging/build_studio.py

build:          ## build/에 실행 폴더, tar.gz, deb 만들기
	$(PYTHON) packaging/build.py

install: build  ## 현재 사용자에게 설치
	build/HHwpEditor-*/install.sh

uninstall:
	packaging/install.sh --uninstall

clean:
	rm -rf build
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
