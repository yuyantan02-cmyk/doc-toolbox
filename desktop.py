#!/usr/bin/env python3
"""Windows 软件版入口：启动本地后端并自动打开浏览器。

双击 exe 后：找一个空闲端口在本机启动服务，打开默认浏览器到工具箱界面；
关闭浏览器不会退出程序——在任务栏/控制台关闭窗口即退出（打包为无控制台时，
从任务管理器结束 doc-toolbox.exe 即可；后续版本可加托盘图标）。
"""
import socket
import threading
import webbrowser

import uvicorn

from app.main import app


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
