"""手动执行老品季节性提前加订扫描。

用法：
  python -m scripts.run_old_product_advance_add
"""

import asyncio
import json

from app.services.old_product_advance_add import scan_old_product_advance_add


async def main() -> None:
    stats = await scan_old_product_advance_add()
    print(json.dumps(stats, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
