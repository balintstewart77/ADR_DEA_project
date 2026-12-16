def pytest_addoption(parser):
    parser.addoption("--require-browser", action="store_true", help="Fail if Playwright or Chromium is unavailable")
