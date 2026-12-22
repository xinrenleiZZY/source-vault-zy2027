# -*- coding: utf-8 -*-
import os

import uvicorn


if __name__ == "__main__":
    uvicorn.run(
        "server.api:app",
        host=os.environ.get("HCC_BIND", "0.0.0.0"),
        port=int(os.environ.get("HCC_PORT", "7700")),
        workers=1,
    )
