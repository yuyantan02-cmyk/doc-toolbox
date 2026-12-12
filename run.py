#!/usr/bin/env python3
"""启动文档工具箱 Web 界面：python run.py → http://localhost:8000"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
