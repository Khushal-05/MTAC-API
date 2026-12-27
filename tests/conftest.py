import asyncio
import selectors
import sys

if sys.platform == "win32":
    def pytest_asyncio_loop_factories():
        return {"selector": lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())}
