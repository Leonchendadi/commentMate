.PHONY: help install install-dev test lint format clean run api frontend build

help:
	@echo "commentMate 项目管理命令"
	@echo ""
	@echo "可用命令:"
	@echo "  install      - 安装项目依赖"
	@echo "  install-dev  - 安装开发依赖"
	@echo "  test         - 运行测试"
	@echo "  test-cov     - 运行测试并生成覆盖率报告"
	@echo "  lint         - 运行代码检查"
	@echo "  format       - 格式化代码"
	@echo "  clean        - 清理构建文件"
	@echo "  run          - 运行示例"
	@echo "  api          - 启动 API 服务"
	@echo "  frontend     - 启动前端开发服务器"
	@echo "  build        - 构建包"

install:
	pip install -e .

install-dev:
	pip install -e ".[dev,api]"
	pre-commit install

test:
	pytest -v

test-cov:
	pytest -v --cov=commentmate --cov-report=html --cov-report=term

lint:
	ruff check src tests
	mypy src

format:
	black src tests
	ruff check --fix src tests

clean:
	rm -rf build/ dist/ *.egg-info/
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name ".coverage" -delete
	rm -rf htmlcov/ .pytest_cache/

run:
	python examples/basic_usage.py

api:
	uvicorn commentmate.api.server:app --reload --host 0.0.0.0 --port 8000

frontend:
	cd frontend && npx vite --host 0.0.0.0 --port 3000

build: clean
	python -m build
