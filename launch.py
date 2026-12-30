"""Run the NewsAI 4 local web application."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("workbench.server:app", host="127.0.0.1", port=8740, access_log=False)
